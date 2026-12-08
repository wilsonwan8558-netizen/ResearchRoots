"""REST API. Every response that depends on papers names its corpus and data source."""
import asyncio
from collections import OrderedDict
import json
import re
import time
import uuid
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from .. import __version__
from ..agent import AIDisabled, expand_query, filter_relevant, make_provider, relate, summarize
from ..agent.providers import ProviderError
from ..config import ROOT, settings
from ..data import RetrievalError, load_snapshot, search_openalex

EVALUATIONS = {  # existing, genuine experiment results shown on the Evaluation page
    "native_qwen3_1.7b": "experiments/stage41_qwen_frozen/evaluation_results.json",
    "compact_qwen3_1.7b": "experiments/sprint_compact_frozen_v2/evaluation_results.json",
}


class Corpora:
    """Snapshot is always available; live corpora are kept in memory (and on disk for MCP)."""
    def __init__(self, limit=8):
        self.items, self.limit = OrderedDict(), limit
        self.snapshot = load_snapshot()

    def add(self, corpus):
        self.items[corpus.id] = corpus
        self.items.move_to_end(corpus.id)
        while len(self.items) > self.limit:
            self.items.popitem(last=False)
        return corpus

    def get(self, corpus_id):
        if corpus_id == "snapshot":
            return self.snapshot
        if corpus_id not in self.items:
            raise KeyError(corpus_id)
        return self.items[corpus_id]

    def file_for(self, corpus):
        """None for the snapshot (the MCP server loads it by default)."""
        if corpus.id == "snapshot":
            return None
        return corpus.save(settings()["state_dir"] / "corpora" / f"{corpus.id}.json")


corpora = None
agent_lock = asyncio.Lock()


def registry():
    global corpora
    if corpora is None:
        corpora = Corpora()
    return corpora


def clean_topic(text):
    """Split glued acronyms ("hybridRL" -> "hybrid RL") and squeeze whitespace."""
    return " ".join(re.sub(r"(?<=[a-z])(?=[A-Z]{2,}\b)", " ", str(text)).split())[:200]


def seed_judge(cfg):
    """LLM relevance check for keyword seed candidates (runs inside the search thread); None without AI."""
    try:
        provider = make_provider(cfg)
    except ValueError:
        return None
    if provider is None:
        return None
    return lambda topic, papers: asyncio.run(filter_relevant(provider, topic, papers))


def error(message, status):
    return JSONResponse({"error": message}, status_code=status)


async def read_json(request, limit=20000):
    body = await request.body()
    if len(body) > limit:
        raise ValueError("request too large")
    data = json.loads(body or b"{}")
    if not isinstance(data, dict):
        raise ValueError("JSON object expected")
    return data


def ranked_row(row, mode):
    return {"rank": row["rank"], "id": row["id"], "title": row["title"], "publication_date": row["publication_date"],
            "citation_count": row["citation_count"], "score": row[mode]["score"],
            "components": row[mode]["normalized_components"], "raw_components": row["raw"],
            "effective_weights": row[mode]["effective_weights"]}


def surname(paper):
    name = next((a.get("name") for a in paper.authors if a.get("name")), None)
    return name.split()[-1] if name else "Unknown"


def corpus_payload(c, top, extra=()):
    """Top-`top` papers of each ranking (plus `extra` papers, e.g. cited by the agent) and the edges among them."""
    established = [ranked_row(r, "established") for r in c.established[:top]]
    emerging = [ranked_row(r, "emerging") for r in c.emerging[:top]]
    shown = {r["id"] for r in established} | {r["id"] for r in emerging} | {pid for pid in extra if pid in c.papers}
    est_rank = {r["id"]: r["rank"] for r in c.established}
    emg_rank = {r["id"]: r["rank"] for r in c.emerging}
    nodes = []
    for pid in sorted(shown):
        p = c.papers[pid]
        year = (p.publication_date or "")[:4]
        nodes.append({"id": pid, "title": p.title, "year": year, "citations": p.citation_count,
                      "authors": [a.get("name") for a in p.authors[:3] if a.get("name")],
                      "label": f"{surname(p)}, {year or 'n.d.'}",
                      "established_rank": est_rank.get(pid), "emerging_rank": emg_rank.get(pid)})
    edges = [{"source": a, "target": b} for a, b in c.graph.edges() if a in shown and b in shown]
    return {"corpus_id": c.id, "topic": c.topic, "as_of": c.as_of, "provenance": c.provenance,
            "stats": c.stats, "shown": top, "corpus_size": len(c.papers),
            "established": established, "emerging": emerging,
            "graph": {"nodes": nodes, "edges": edges, "direction": "citing -> cited"}}


def find_corpus(request):
    try:
        return registry().get(request.path_params["corpus_id"])
    except KeyError:
        raise LookupError("unknown corpus; run a new search") from None


async def get_corpus(request: Request):
    try:
        c = find_corpus(request)
    except LookupError as exc:
        return error(str(exc), 404)
    top = min(max(int(request.query_params.get("top", settings()["max_papers"])), 5), 200)
    return JSONResponse(corpus_payload(c, top))


async def explore(request: Request):
    """Build a corpus for a topic: live OpenAlex if requested, snapshot otherwise or on failure."""
    try:
        data = await read_json(request)
        topic = clean_topic(data.get("topic", ""))
        source = data.get("source") or settings()["data_provider"]
        max_papers = min(max(int(data.get("max_papers", settings()["max_papers"])), 10), 200)
        keywords = [str(k)[:120] for k in data.get("keywords") or []][:5]
    except (ValueError, TypeError):
        return error("invalid request", 400)
    notice = None
    if source in ("openalex", "live") and topic:
        start = time.monotonic()
        try:
            cfg = settings()
            corpus = await asyncio.to_thread(search_openalex, topic, keywords or None, max_papers,
                                             cfg["openalex_api_key"], cfg["state_dir"] / "openalex_cache",
                                             choose_seeds=seed_judge(cfg))
            corpus.provenance["seconds"] = round(time.monotonic() - start, 2)
            payload = corpus_payload(registry().add(corpus), max_papers)
            if len(corpus.papers) < max_papers:
                payload["notice"] = (f"OpenAlex returned {len(corpus.papers)} unique papers for this topic "
                                     f"(requested {max_papers}). Add keywords to broaden the search.")
            return JSONResponse(payload)
        except RetrievalError as exc:
            notice = f"Live search unavailable ({exc}). Showing the frozen MBRL demonstration dataset instead."
    elif source in ("openalex", "live"):
        notice = "No topic given. Showing the frozen MBRL demonstration dataset."
    payload = corpus_payload(registry().snapshot, max_papers)
    payload["notice"] = notice or "Snapshot mode: frozen 200-paper model-based reinforcement learning dataset."
    payload["fallback"] = notice is not None and bool(topic)
    return JSONResponse(payload)


async def search(request: Request):
    try:
        c = find_corpus(request)
    except LookupError as exc:
        return error(str(exc), 404)
    items, total = c.search(request.query_params.get("q", "")[:300], 20)
    return JSONResponse({"items": items, "total": total})


async def paper(request: Request):
    try:
        c = find_corpus(request)
        p = c.resolve(request.path_params["paper_id"])
    except LookupError as exc:
        return error(str(exc), 404)
    except ValueError as exc:
        return error(str(exc), 404)
    ranks = {mode: next((r["rank"] for r in rows if r["id"] == p.id), None)
             for mode, rows in (("established", c.established), ("emerging", c.emerging))}
    def titled(ids):
        return [{"id": i, "title": c.papers[i].title} for i in sorted(ids) if i in c.papers]
    return JSONResponse(c.details(p, 6000) | {"counts_by_year": p.counts_by_year, "ranks": ranks,
                        "references_in_corpus": titled(c.graph.successors(p.id)),
                        "cited_by_in_corpus": titled(c.graph.predecessors(p.id)), "corpus_id": c.id})


async def ai_call(coro):
    try:
        return JSONResponse(await coro)
    except AIDisabled as exc:
        return JSONResponse({"ai_enabled": False, "message": str(exc)})
    except ProviderError as exc:
        return JSONResponse({"ai_enabled": True, "error": exc.kind, "message": str(exc)}, status_code=503)
    except ValueError as exc:
        return error(str(exc), 400)


async def paper_summary(request: Request):
    try:
        c = find_corpus(request)
        data = await read_json(request)
        p = c.resolve(str(data.get("paper_id", "")))
    except (LookupError, ValueError) as exc:
        return error(str(exc), 404)
    return await ai_call(summarize(make_provider(), c.details(p, 6000)))


async def relation(request: Request):
    try:
        c = find_corpus(request)
        data = await read_json(request)
        a, b = c.resolve(str(data.get("a", ""))), c.resolve(str(data.get("b", "")))
    except (LookupError, ValueError) as exc:
        return error(str(exc), 404)
    if a.id == b.id:
        return error("choose two different papers", 400)
    return await ai_call(relate(make_provider(), c, a, b))


async def keywords(request: Request):
    try:
        topic = clean_topic((await read_json(request)).get("topic", ""))
    except ValueError:
        return error("invalid request", 400)
    if not topic:
        return error("topic required", 400)
    async def run():
        provider = make_provider()
        return {"keywords": await expand_query(provider, topic), "ai_enabled": provider is not None}
    return await ai_call(run())


async def agent(request: Request):
    """Run the MCP tool-calling agent (native or compact) over the selected corpus."""
    try:
        c = find_corpus(request)
        data = await read_json(request)
        query, mode = str(data.get("query", "")).strip(), data.get("mode", "native")
        if not 1 <= len(query) <= 2000 or mode not in ("native", "compact"):
            raise ValueError("query (1-2000 chars) and mode native|compact required")
    except (LookupError, ValueError) as exc:
        return error(str(exc), 400)
    cfg = settings()
    if cfg["llm_provider"] in ("", "none"):
        return JSONResponse({"ai_enabled": False, "message": "AI features are disabled (LLM_PROVIDER=none)."})
    if agent_lock.locked():
        return error("one agent request at a time; retry shortly", 429)
    async with agent_lock:
        notice = None
        if data.get("search"):
            # Retrieval step: LLM keywords for the question, live OpenAlex search, and the result becomes the corpus.
            try:
                keywords = await expand_query(make_provider(cfg), query[:200])
                keywords = keywords[1:] or keywords  # search the LLM keywords, not the whole question sentence
            except (ProviderError, AIDisabled, ValueError):
                keywords = [query[:200]]
            try:
                corpus = await asyncio.to_thread(search_openalex, clean_topic(query), keywords, cfg["max_papers"],
                                                 cfg["openalex_api_key"], cfg["state_dir"] / "openalex_cache",
                                                 choose_seeds=seed_judge(cfg))
                c = registry().add(corpus)
                notice = f"Searched OpenAlex for: {', '.join(keywords)} ({len(corpus.papers)} papers)."
            except RetrievalError as exc:
                notice = f"Live search unavailable ({exc}); the agent used the corpus currently shown."
        run_id = str(uuid.uuid4())
        out = cfg["state_dir"] / "runs" / run_id
        corpus_file = registry().file_for(c)
        if mode == "compact":
            from ..agent.compact import CompactQwen, run_compact
            # The web app uses the configured local model; larger models get a longer deadline than the evaluated 1.7B setup.
            result = await run_compact(query, CompactQwen(cfg["ollama_base_url"], cfg["ollama_model"], timeout=240), out,
                                       corpus_file=corpus_file, deadline=600)
        else:
            from ..agent.native import run_agent
            provider = make_provider(cfg)
            budget = 64000 if cfg["llm_provider"] == "ollama" else 32000  # matches the web app's 16k-token local context
            result = await run_agent(query, provider, out, corpus_file=corpus_file, max_context_chars=budget, snap=True)
    answer = result["answer"] or {}
    cited = [a.get("paper_id") for a in answer.get("assessments", [])]
    cited += [pid for r in answer.get("relationships", []) for pid in (r.get("source_id"), r.get("target_id"))]
    cited = list(dict.fromkeys(pid for pid in cited if pid in c.papers))
    return JSONResponse({"run_id": run_id, "corpus_id": c.id, "answer": result["answer"], "metrics": result["metrics"],
                         "notice": notice, "agent_papers": cited, "corpus": corpus_payload(c, cfg["max_papers"], cited)},
                        status_code=200 if result["answer"] else 503)


async def evaluation(request: Request):
    """Existing measured results; nothing here is generated at request time."""
    rows = []
    for name, rel in EVALUATIONS.items():
        path = ROOT / rel
        if not path.exists():
            continue
        d = json.loads(path.read_text(encoding="utf-8"))
        rows.append({"name": name, "file": rel, "provider": d.get("provider"), "model": d.get("model"),
                     "agent_task_passed": d.get("agent_task_passed"), "agent_task_total": d.get("agent_task_total"),
                     "protocol_passed": d.get("protocol_passed"), "protocol_total": d.get("protocol_total"),
                     "schema_invalid_outputs": d.get("schema_invalid_outputs"),
                     "unsupported_evidence_outputs": d.get("unsupported_evidence_outputs"),
                     "mean_task_latency_s": d.get("mean_task_latency_s"),
                     "cases": [{"id": x["id"], "passed": x["passed"], "failures": x.get("failures", [])} for x in d.get("cases", [])]})
    return JSONResponse({"evaluations": rows, "note": "Frozen 12-task agent suite (evaluation/cases.json). Results are historical measurements."})


async def status(request: Request):
    cfg = settings()
    provider = None
    try:
        provider = make_provider(cfg)
        llm = {"provider": cfg["llm_provider"], "enabled": provider is not None,
               "model": getattr(provider, "model", None)}
    except ValueError as exc:
        llm = {"provider": cfg["llm_provider"], "enabled": False, "error": str(exc)}
    if cfg["llm_provider"] == "groq":
        llm["credentials_present"] = bool(cfg["groq_api_key"])
    elif cfg["llm_provider"] == "gemini":
        llm["credentials_present"] = bool(cfg["gemini_api_key"])
    llm["ollama_model"] = cfg["ollama_model"]  # used by the compact pipeline
    if llm.get("credentials_present") is False:
        llm["enabled"] = False  # no key: the UI must not offer AI
    snap = registry().snapshot
    return JSONResponse({"status": "ok", "version": __version__,
                         "data": {"default_provider": cfg["data_provider"], "openalex_key_present": bool(cfg["openalex_api_key"]),
                                  "snapshot": {"topic": snap.topic, "papers": len(snap.papers), "as_of": snap.as_of},
                                  "live_corpora_cached": len(registry().items), "max_papers": cfg["max_papers"]},
                         "llm": llm, "mcp": {"transport": "stdio", "tools": 6}})


async def ready(request: Request):
    """Real MCP check: start the stdio server, list tools and call one."""
    from ..mcp.client import call, connect
    try:
        async with connect(timeout=10) as session:
            tools = await session.list_tools()
            result = await call(session, "rank_candidates", {"limit": 1})
        return JSONResponse({"status": "ok", "tools": len(tools.tools), "engine_ready": not result["is_error"]})
    except Exception:
        return JSONResponse({"status": "unavailable", "component": "MCP"}, status_code=503)


async def health(request: Request):
    registry()
    return JSONResponse({"status": "ok"})


routes = [
    Route("/health", health), Route("/ready", ready),
    Route("/api/status", status), Route("/api/evaluation", evaluation),
    Route("/api/explore", explore, methods=["POST"]), Route("/api/keywords", keywords, methods=["POST"]),
    Route("/api/corpus/{corpus_id}", get_corpus),
    Route("/api/corpus/{corpus_id}/search", search),
    Route("/api/corpus/{corpus_id}/paper/{paper_id:path}", paper),
    Route("/api/corpus/{corpus_id}/summary", paper_summary, methods=["POST"]),
    Route("/api/corpus/{corpus_id}/relation", relation, methods=["POST"]),
    Route("/api/corpus/{corpus_id}/agent", agent, methods=["POST"]),
]
