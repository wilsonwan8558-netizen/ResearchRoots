"""Local CLI: retrieval -> normalized records -> graph -> explainable rankings."""
import argparse
import csv
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time
import networkx as nx
from . import __version__
from .data.openalex import OpenAlexClient, RetrievalError, atomic_json
from .ranking.graph import analyze_graph, build_graph
from .models import deduplicate, parse_work
from .ranking.ranking import DEFAULT, rank_papers, validate_config
from .ranking.diagnostics import inspect_families


def csv_rank(path, rows, mode):
    fields = ["rank","id","title","doi","publication_date","citation_count","age_years","score",
              "raw_components","normalized_components","effective_weights"]
    with path.open("w",newline="",encoding="utf-8") as f:
        writer = csv.DictWriter(f,fieldnames=fields)
        writer.writeheader()
        for r in rows:
            out = {k:r.get(k) for k in fields[:7]}
            # JSON is the canonical raw export. Neutralize spreadsheet formulas in CSV.
            for k,v in out.items():
                if isinstance(v,str) and v.startswith(("=","+","-","@")):
                    out[k] = "'"+v
            writer.writerow(out | {"score":r[mode]["score"],"raw_components":json.dumps(r["raw"]),
                                   "normalized_components":json.dumps(r[mode]["normalized_components"]),
                                   "effective_weights":json.dumps(r[mode]["effective_weights"])})


def run(args):
    started = time.monotonic()
    output = Path(args.output_dir)
    if output.exists() and any(output.iterdir()):
        raise ValueError("output directory must be empty or new; preserve prior experiments")
    output.mkdir(parents=True,exist_ok=True)
    cfg = json.loads(Path(args.config).read_text()) if args.config else DEFAULT
    validate_config(cfg)
    client = OpenAlexClient(args.cache_dir, offline=args.offline, refresh=args.refresh,
                            max_requests=args.max_requests,search_scope=args.search_scope,match=args.match)
    papers, rejected, raw_count = [], [], 0
    retrieval_error = None
    try:
        for raw in client.works(args.topic,args.sampling):
            raw_count += 1
            try:
                papers.append(parse_work(raw))
            except (ValueError,TypeError,AttributeError) as exc:
                rejected.append({"id":raw.get("id") if isinstance(raw,dict) else None,"reason":str(exc)})
            papers = deduplicate(papers)
            if len(papers)>=args.max_papers:
                break
    except (RetrievalError,json.JSONDecodeError) as exc:
        retrieval_error = str(exc)
    provenance = client.provenance
    observed_date = max((x["fetched_at"][:10] for x in provenance),default=datetime.now(timezone.utc).date().isoformat())
    as_of = date.fromisoformat(args.as_of or observed_date)
    if as_of.isoformat()<observed_date:
        raise ValueError("as-of predates retrieval: current citation totals cannot be backdated")
    graph = build_graph(papers)
    pageranks, stats = analyze_graph(graph,papers,cfg["pagerank_alpha"])
    established,emerging,components = rank_papers(papers,pageranks,as_of,cfg)
    families = inspect_families(papers,established,emerging)
    metadata = [p.to_dict() for p in papers]
    atomic_json(output/"papers.json",metadata)
    atomic_json(output/"citation_graph.json",nx.node_link_data(graph,edges="edges"))
    # GraphML preserves node/edge semantics for desktop graph viewers.
    nx.write_graphml(graph,output/"citation_graph.graphml")
    for mode,rows in (("established",established),("emerging",emerging)):
        atomic_json(output/(mode+"_roots.json"),rows)
        csv_rank(output/(mode+"_roots.csv"),rows,mode)
    atomic_json(output/"scoring_components.json",components)
    atomic_json(output/"family_diagnostics.json",families)
    atomic_json(output/"graph_statistics.json",stats)
    # Include cache payloads used by the run for self-contained offline replay.
    for name in {p["cache_file"] for p in provenance}:
        entry = json.loads((Path(args.cache_dir)/name).read_text())
        atomic_json(output/"snapshot_cache"/name,entry)
    summary = {
        "status":"retrieval_failed" if retrieval_error and not papers else "partial" if retrieval_error or any(p.get("source_timed_out") for p in provenance) else "ok",
        "error":retrieval_error,"data_kind":"OpenAlex API records (not synthetic)",
        "software_version":__version__,"python_version":sys.version.split()[0],"networkx_version":nx.__version__,
        "topic":args.topic,"sampling":args.sampling,"search_scope":args.search_scope,"match":args.match,"requested_max_papers":args.max_papers,
        "retrieved_unique_papers":len(papers),"raw_records_consumed":raw_count,
        "duplicates_collapsed":raw_count-len(rejected)-len(papers),"rejected_records":rejected,
        "offline":args.offline,"network_requests":client.requests,"cache_hits":client.cache_hits,
        "as_of":as_of.isoformat(),"snapshot_latest_date":observed_date,"config":cfg,
        "provenance":provenance,"wall_seconds":round(time.monotonic()-started,6),
        "metadata_sha256":hashlib.sha256(json.dumps(metadata,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
        "ranked_established":len(established),"ranked_emerging":len(emerging),
        "missing_abstracts":sum(p.abstract is None for p in papers),
        "missing_dates":sum(p.publication_date is None for p in papers),
        "missing_citation_counts":sum(p.citation_count is None for p in papers),
        "growth_available_emerging":sum(r["raw"]["historical_growth"] is not None for r in emerging),
        "warnings":["Heuristic candidate rankings, not proof of originality or future influence.",
                    "Retrieved sample is topic-search-dependent, not a complete field census.",
                    "Mixed sampling round-robins relevance/citation/date streams and may favor reviews or off-topic terms.",
                    "PageRank covers retrieved internal citations only; external reference metadata is unknown.",
                    "Missing components have zero effective weight; remaining weights renormalize per paper.",
                    "Historical annual counts are retrospective source data, not archived contemporaneous snapshots.",
                    "Anonymous live retrieval is limited to first pages; verified free key required for cursor continuation."],
    }
    if len(papers)<args.max_papers:
        summary["warnings"].append("Fewer unique papers than requested; inspect pagination, credentials and retrieval errors.")
    atomic_json(output/"summary.json",summary)
    print(json.dumps({k:summary[k] for k in ("status","retrieved_unique_papers","network_requests","cache_hits","ranked_emerging","wall_seconds")},indent=2))
    for mode,rows in (("established",established),("emerging",emerging)):
        if args.mode in ("both",mode):
            print("\n"+mode.upper()+" ROOTS (heuristic candidates)")
            for r in rows[:10]:
                print(f"{r['rank']:2} {r[mode]['score']:.4f} | {r['title']} | {r['id']}")
    if retrieval_error:
        print("Retrieval issue: "+retrieval_error,file=sys.stderr)
    return 2 if retrieval_error or not papers else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="ResearchRoots: explainable OpenAlex candidate rankings")
    parser.add_argument("--topic",required=True)
    parser.add_argument("--max-papers",type=int,default=200)
    parser.add_argument("--mode",choices=["established","emerging","both"],default="both",
                        help="which ranking to print; both are always exported")
    parser.add_argument("--sampling",choices=["mixed","relevance"],default="mixed")
    parser.add_argument("--search-scope",choices=["title_abstract","fulltext"],default="title_abstract")
    parser.add_argument("--match",choices=["phrase","terms"],default="phrase")
    parser.add_argument("--output-dir",required=True)
    parser.add_argument("--cache-dir",default="data/cache")
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--offline",action="store_true")
    group.add_argument("--refresh",action="store_true")
    parser.add_argument("--max-requests",type=int,default=20)
    parser.add_argument("--config",help="JSON scoring settings; see config/default.json")
    parser.add_argument("--as-of",help="YYYY-MM-DD, defaults to source snapshot date, not offline rerun date")
    args=parser.parse_args(argv)
    if not 1<=args.max_papers<=1000 or not 1<=args.max_requests<=100:
        parser.error("max-papers must be 1..1000 and max-requests 1..100")
    try:
        return run(args)
    except (ValueError,OSError,RetrievalError) as exc:
        print("ResearchRoots: "+str(exc),file=sys.stderr)
        return 2
