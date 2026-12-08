"""Run unit tests and two isolated offline processes, record genuine local evidence."""
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def main():
    tests=subprocess.run([sys.executable,"-B","-m","unittest","discover","-s","tests","-v"],
                         cwd=ROOT,capture_output=True,text=True)
    (ROOT/"experiments/test_results.txt").write_text(tests.stdout+tests.stderr)
    if tests.returncode:
        print(tests.stdout+tests.stderr)
        raise SystemExit(tests.returncode)
    stamp=datetime.now(ZoneInfo("America/New_York")).strftime("%Y%m%d_%H%M%S_%f")
    runs=[]
    for label in ("a","b"):
        out=ROOT/"experiments"/("verified_"+stamp+"_"+label)
        args=[sys.executable,"-B","-m","researchroots","--topic","model-based reinforcement learning",
              "--max-papers","200","--offline","--config","config/default.json",
              "--cache-dir","data/snapshots/mbrl_2026-12-02","--output-dir",str(out)]
        result=subprocess.run(args,cwd=ROOT,capture_output=True,text=True,check=True)
        (out/"execution.log").write_text(result.stdout+result.stderr)
        runs.append(out)
    deterministic=["papers.json","citation_graph.json","citation_graph.graphml",
                   "established_roots.json","emerging_roots.json","scoring_components.json",
                   "graph_statistics.json","family_diagnostics.json"]
    hashes={}
    for name in deterministic:
        a,b=[(r/name).read_bytes() for r in runs]
        assert a==b,name+" was not deterministic"
        hashes[name]=hashlib.sha256(a).hexdigest()
    summaries=[json.loads((r/"summary.json").read_text()) for r in runs]
    assert all(s["network_requests"]==0 and s["status"]=="ok" for s in summaries)
    evidence={"date":datetime.now(ZoneInfo("America/New_York")).isoformat(),
              "unit_test_exit_code":tests.returncode,"test_log":"experiments/test_results.txt",
              "separate_process_offline_runs":[str(r.relative_to(ROOT)) for r in runs],
              "byte_identical_artifacts_sha256":hashes,
              "offline_seconds":[s["wall_seconds"] for s in summaries],
              "network_requests":[s["network_requests"] for s in summaries],
              "source_sha256":{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
                               for p in sorted((ROOT/"src").rglob("*.py"))}}
    (ROOT/"experiments/reproducibility.json").write_text(json.dumps(evidence,indent=2)+"\n")
    primary=runs[0]
    stats=json.loads((primary/"graph_statistics.json").read_text())
    families=json.loads((primary/"family_diagnostics.json").read_text())
    receipts=json.loads((ROOT/"experiments/retrieval_receipts.json").read_text())
    live,broad=receipts["scoped"],receipts["broad"]
    s=summaries[0]
    lines=["# Stage 3 validation — Model-Based Reinforcement Learning", "",
           "Generated from actual cached OpenAlex responses and measured local runs. No synthetic records were used for these rankings. Unit fixtures are synthetic and separate.","",
           f"Validation timestamp: {evidence['date']}. Source snapshot date (UTC): {s['as_of']}. The live retrieval took place December 1, 2026 America/New_York (December 2 UTC).", "",
           f"Final reproducible run: `{primary.relative_to(ROOT)}`. Both separate-process runs made zero network calls; eight deterministic artifacts matched byte-for-byte. Wall times: {evidence['offline_seconds']} seconds. summaries differ in timing/path/provenance counters by design.","",
           "## Actual retrieval", "",
           f"Scoped quoted title/abstract mixed search: {live['network_requests']} real requests, {live['wall_seconds']:.3f} seconds end-to-end, {s['raw_records_consumed']} records consumed, {s['duplicates_collapsed']} duplicate records collapsed, {s['retrieved_unique_papers']} unique papers. The three first-page responses each contain up to 100 records; round-robin processing stops at 200 unique IDs. No verified key was used; cursor continuation is unit-tested, not live-tested.","",
           f"Missing abstracts: {s['missing_abstracts']}; missing publication dates: {s['missing_dates']}; missing citation counts: {s['missing_citation_counts']}. Emerging eligible: {s['ranked_emerging']}; reported complete-year growth available for {s['growth_available_emerging']} of them.","",
           f"Earlier broad fulltext/terms run: {broad['retrieved_unique_papers']} papers, {broad['network_requests']} calls, {broad['wall_seconds']:.3f} seconds. It ranked general RL/LLM papers highly and missed all four requested families; retained as retrieval-policy evidence, not silently discarded. The later query scopes text generically; no named-paper query or scoring bonus was used.","",
           "## Graph statistics", "", "```json",json.dumps(stats,indent=2),"```","",
           "External reference nodes have only stable IDs, not fabricated titles or full reference lists. Coverage is observed-reference coverage only; global missing references cannot be counted.","",
           "## Family diagnostics", "", "```json",json.dumps(families,indent=2),"```","",
           "Only TD-MPC2 is a confirmed title-family match in this sample. Name-only Dreamer matches are ambiguous, not confirmation of the canonical Dreamer line. PlaNet, original Dreamer and TD-MPC remain retrieval gaps. No ranking was adjusted to fix them.",""]
    for mode in ("established","emerging"):
        rows=json.loads((primary/(mode+"_roots.json")).read_text())
        lines += ["## Top 10 "+mode.title()+" Roots", "", "| Rank | Paper | Citations | Score |", "|---:|---|---:|---:|"]
        for r in rows[:10]:
            title=(r["title"] or "Unknown title").replace("|","\\|")
            lines.append(f"| {r['rank']} | [{title}]({r['id']}) | {r['citation_count']} | {r[mode]['score']:.6f} |")
        lines += [""]
    lines += ["## Tests and boundaries", "", "See test_results.txt for exact test names, count, duration and exit status. Tests cover parsing, missingness, stable identifiers and transitive deduplication, edge direction with analytic PageRank, ranking arithmetic, date eligibility, growth semantics, cache integrity, secret-free URLs, offline misses, pagination and rate-limit/network errors. No expert-labelled scientific-quality evaluation has been performed.","",
              "Rankings are sample-dependent heuristic candidates. False topical matches and surveys remain; the Emerging list includes some imperfect topic matches. Five-year eligibility does not itself imply early discovery. Current cumulative counts and retrospective yearly incidence are not a historical backtest. LLM semantic analysis, MCP wrappers, providers, dashboard, Docker and evaluation harness are Stage 4 interfaces only.","",
              "Reproduce from repository root: `.venv/bin/python scripts/validate.py`. It creates fresh output directories, reruns all tests and verifies byte identity without network. For live retrieval and one-shot offline CLI commands, see README.md."]
    (ROOT/"experiments/VALIDATION.md").write_text("\n".join(lines)+"\n")
    print(tests.stderr.strip().splitlines()[-4:])
    print(json.dumps({"offline_runs":evidence["separate_process_offline_runs"],"seconds":evidence["offline_seconds"],"byte_identical":len(hashes)}))


if __name__=="__main__":main()
