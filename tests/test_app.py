"""API, corpus sharing and AI-disabled behaviour. Fake providers here are software fixtures only."""
import asyncio
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from starlette.testclient import TestClient
from researchroots.agent import analysis
from researchroots.agent.providers import Reply
from researchroots.api import routes
from researchroots.app import app
from researchroots.data import Corpus, RetrievalError, load_corpus_file, load_snapshot
from researchroots.mcp.client import call, connect


class FakeProvider:
    name, model = "fixture", "fixture-model"
    def __init__(self, text): self.text = text
    async def generate(self, messages, tools): return Reply(text=self.text)


class AuthTests(unittest.TestCase):
    def client(self, **env):
        base = {"LLM_PROVIDER": "none", "DATA_PROVIDER": "snapshot", "AUTH_ENABLED": "1", "AUTH_USERNAME": "unit", "AUTH_PASSWORD": "pa:ss word"}
        self.enterContext(patch.dict(os.environ, {**base, **env}))
        return TestClient(app)

    def test_site_and_api_need_credentials_but_health_is_public(self):
        c = self.client()
        self.assertEqual(c.get("/health").status_code, 200)
        for path in ("/", "/js/app.js", "/api/status"):
            r = c.get(path)
            self.assertEqual(r.status_code, 401); self.assertIn("Basic", r.headers["www-authenticate"])
        self.assertEqual(c.get("/api/status", auth=("unit", "wrong")).status_code, 401)
        self.assertEqual(c.post("/api/keywords", json={"question": "x"}, auth=("other", "pa:ss word")).status_code, 401)
        self.assertEqual(c.get("/api/status", auth=("unit", "pa:ss word")).status_code, 200)
        self.assertEqual(c.get("/", auth=("unit", "pa:ss word")).status_code, 200)

    def test_disabled_by_default_and_fails_closed_without_credentials(self):
        self.assertEqual(self.client(AUTH_ENABLED="0").get("/api/status").status_code, 200)
        self.assertEqual(self.client(AUTH_PASSWORD="").get("/api/status").status_code, 503)


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.env = patch.dict(os.environ, {"LLM_PROVIDER": "none", "DATA_PROVIDER": "snapshot", "STATE_DIR": cls.tmp.name})
        cls.env.start()
        cls.client = TestClient(app)
        cls.snapshot = routes.registry().snapshot

    @classmethod
    def tearDownClass(cls):
        cls.env.stop(); cls.tmp.cleanup()

    def test_status_reports_disabled_ai(self):
        s = self.client.get("/api/status").json()
        self.assertFalse(s["llm"]["enabled"]); self.assertEqual(s["data"]["snapshot"]["papers"], 200)

    def test_snapshot_corpus_labels_source_and_matches_engine(self):
        d = self.client.get("/api/corpus/snapshot?top=200").json()
        self.assertEqual(d["provenance"]["mode"], "snapshot"); self.assertEqual(d["topic"], "model-based reinforcement learning")
        self.assertEqual([r["id"] for r in d["established"]], [r["id"] for r in self.snapshot.established])
        self.assertEqual(len(d["graph"]["nodes"]), len({r["id"] for r in d["established"] + d["emerging"]}))
        self.assertTrue(all(self.snapshot.graph.has_edge(e["source"], e["target"]) for e in d["graph"]["edges"]))

    def test_display_size_follows_max_papers(self):
        d = self.client.get("/api/corpus/snapshot?top=10").json()
        self.assertEqual(len(d["established"]), 10)
        shown = {n["id"] for n in d["graph"]["nodes"]}
        self.assertEqual(shown, {r["id"] for r in d["established"] + d["emerging"]})
        self.assertTrue(all(e["source"] in shown and e["target"] in shown for e in d["graph"]["edges"]))
        self.assertEqual(len(self.client.get("/api/corpus/snapshot").json()["established"]), 50)

    def test_paper_details_and_unknown_paper(self):
        pid = self.snapshot.established[0]["id"]
        d = self.client.get(f"/api/corpus/snapshot/paper/{pid}").json()
        self.assertEqual(d["ranks"]["established"], 1); self.assertIn("counts_by_year", d)
        self.assertEqual(self.client.get("/api/corpus/snapshot/paper/W0").status_code, 404)
        self.assertEqual(self.client.get("/api/corpus/nope").status_code, 404)

    def test_ai_disabled_never_invents_answers(self):
        a, b = self.snapshot.established[0]["id"], self.snapshot.established[1]["id"]
        s = self.client.post("/api/corpus/snapshot/summary", json={"paper_id": a}).json()
        self.assertFalse(s["ai_enabled"]); self.assertNotIn("summary", s)
        r = self.client.post("/api/corpus/snapshot/relation", json={"a": a, "b": b}).json()
        self.assertIsNone(r["inferred"]); self.assertIn("verified_citations", r)
        self.assertEqual(self.client.post("/api/corpus/snapshot/relation", json={"a": a, "b": a}).status_code, 400)
        self.assertFalse(self.client.post("/api/corpus/snapshot/agent", json={"query": "x"}).json()["ai_enabled"])

    def test_live_failure_falls_back_with_explicit_notice(self):
        with patch.object(routes, "search_openalex", side_effect=RetrievalError("synthetic outage")):
            d = self.client.post("/api/explore", json={"topic": "computer vision", "source": "openalex"}).json()
        self.assertEqual(d["corpus_id"], "snapshot"); self.assertTrue(d["fallback"])
        self.assertIn("frozen MBRL demonstration dataset", d["notice"])

    def test_live_success_registers_new_corpus(self):
        papers = list(self.snapshot.papers.values())[:40]
        live = Corpus(papers, "synthetic live topic", "2026-12-07", {"mode": "live", "paper_count": 40})
        with patch.object(routes, "search_openalex", return_value=live):
            d = self.client.post("/api/explore", json={"topic": "synthetic live topic", "source": "openalex"}).json()
        self.assertEqual(d["corpus_id"], live.id); self.assertEqual(len(d["graph"]["nodes"]), 40)
        self.assertEqual(self.client.get(f"/api/corpus/{live.id}").json()["topic"], "synthetic live topic")


    def test_agent_search_loads_corpus_and_returns_cited_papers(self):
        papers = list(self.snapshot.papers.values())[:40]
        live = Corpus(papers, "hybrid RL", "2026-12-07", {"mode": "live", "paper_count": 40})
        cited = live.established[-1]["id"]  # outside the top rows: must still be drawn
        answer = {"query": "q", "answer": "a", "abstained": False, "limitations": ["x", "x"], "relationships": [],
                  "assessments": [{"paper_id": cited, "title": "t"}]}
        async def fake_agent(query, provider, out, corpus_file=None, max_context_chars=32000, snap=False):
            self.assertEqual(load_corpus_file(corpus_file).id, live.id)
            return {"answer": answer, "metrics": {}}
        async def fake_keywords(provider, topic): return [topic, "hybrid reinforcement learning"]
        with patch.dict(os.environ, {"LLM_PROVIDER": "ollama", "MAX_PAPERS": "20"}), patch.object(routes, "search_openalex", return_value=live) as search, \
             patch.object(routes, "expand_query", fake_keywords), patch("researchroots.agent.native.run_agent", fake_agent):
            d = self.client.post("/api/corpus/snapshot/agent", json={"query": "Find papers related to hybrid RL", "search": True}).json()
        self.assertEqual(search.call_args.args[1], ["hybrid reinforcement learning"])
        self.assertEqual(d["corpus_id"], live.id); self.assertEqual(d["agent_papers"], [cited])
        self.assertIn(cited, {n["id"] for n in d["corpus"]["graph"]["nodes"]})

class SnapEvidenceTests(unittest.TestCase):
    def test_near_copy_quote_snaps_to_delivered_sentence_only(self):
        from researchroots.agent.native import snap_evidence
        pid = "https://openalex.org/W1"
        observed = {"papers": {pid: {"title": "Real Title", "abstract": "We study planning. We propose a hybrid method that mixes offline and online data. It works."}}, "edges": set()}
        data = {"assessments": [{"paper_id": "W1", "title": "real title", "supporting_evidence": [
            {"paper_id": "W9", "field": "abstract", "quote": "we propose a hybrid method mixing offline and online data"},
            {"paper_id": pid, "field": "abstract", "quote": "Completely invented claim about transformers"}]}], "relationships": []}
        self.assertGreater(snap_evidence(data, observed), 0)
        a = data["assessments"][0]
        self.assertEqual((a["paper_id"], a["title"]), (pid, "Real Title"))
        self.assertEqual(a["supporting_evidence"][0], {"paper_id": pid, "field": "abstract", "quote": "We propose a hybrid method that mixes offline and online data."})
        self.assertEqual(a["supporting_evidence"][1]["quote"], "Completely invented claim about transformers")

    def test_elided_quote_keeps_its_verbatim_piece(self):
        from researchroots.agent.native import snap_evidence
        pid = "https://openalex.org/W1"
        text = "Model-based RL has two main steps. First, we cover dynamics model learning, including many details. Second, we cover planning."
        observed = {"papers": {pid: {"title": "T", "abstract": text}}, "edges": set()}
        e = {"paper_id": pid, "field": "abstractS", "quote": "Model-based RL has two main steps. First, we cover dynamics model learning... Second, we cover planning..."}
        snap_evidence({"assessments": [{"paper_id": pid, "supporting_evidence": [e]}]}, observed)
        self.assertEqual(e["field"], "abstract")
        self.assertEqual(e["quote"], "Model-based RL has two main steps. First, we cover dynamics model learning")


class LiveSearchTests(unittest.TestCase):
    def test_seeds_then_citation_expansion_gives_connected_deduplicated_set(self):
        """Synthetic OpenAlex: keyword search finds seeds; their citing/cited papers fill the set."""
        import io
        from urllib.parse import parse_qs, urlparse
        from researchroots.data import OpenAlexClient, search_openalex
        W = lambda n: f"https://openalex.org/W{n}"
        def work(n, title, refs, cites=10):
            return {"id": W(n), "title": title, "publication_date": "2020-01-01", "cited_by_count": cites, "referenced_works": [W(r) for r in refs]}
        seeds = [work(i, f"Seed {i}", [100, 101, 102]) for i in range(1, 6)] + [work(6, "Seed 1", [100])]  # W6 duplicates W1's title
        noise = [work(50 + i, f"Unrelated {i}", []) for i in range(10)]
        def opener(request, timeout):
            q = parse_qs(urlparse(request.full_url).query)
            f = q.get("filter", [""])[0]
            if f.startswith("cites:"):
                n = int(f[len("cites:W"):])
                results = [work(1000 + 10 * n + k, f"Citing {n}-{k}", [n, 100]) for k in range(5)]
            elif f.startswith("openalex_id:"):
                results = [work(int(x[1:]), f"Reference {x}", []) for x in f[len("openalex_id:"):].split("|")]
            else:
                results = seeds + noise
            return io.BytesIO(json.dumps({"meta": {"count": len(results)}, "results": results}).encode())
        factory = lambda cache, **kw: OpenAlexClient(cache, opener=opener, sleep=lambda s: None, **kw)
        with tempfile.TemporaryDirectory() as tmp:
            corpus = search_openalex("synthetic topic", ["synthetic topic"], max_papers=30, api_key="", cache_dir=tmp,
                                     client_factory=factory, choose_seeds=lambda topic, ps: [p for p in ps if p.title.startswith("Seed")])
        titles = [p.title for p in corpus.papers.values()]
        self.assertEqual(len(titles), len(set(titles)))
        self.assertTrue(all(f"Seed {i}" in titles for i in range(1, 6)))
        self.assertFalse(any(t.startswith("Unrelated") for t in titles))
        self.assertGreaterEqual(corpus.graph.number_of_edges(), 30)

    def test_glued_acronyms_are_split(self):
        self.assertEqual(routes.clean_topic("Find papers related to hybridRL "), "Find papers related to hybrid RL")


class CorpusSharingTests(unittest.IsolatedAsyncioTestCase):
    async def test_mcp_reads_the_same_corpus_as_the_api(self):
        snapshot = load_snapshot()
        subset = Corpus(list(snapshot.papers.values())[50:90], "subset", "2026-12-02", {"mode": "live"})
        with tempfile.TemporaryDirectory() as tmp:
            path = subset.save(Path(tmp) / "c.json")
            loaded = load_corpus_file(path)
            self.assertEqual([r["id"] for r in loaded.established], [r["id"] for r in subset.established])
            async with connect(corpus_file=path) as session:
                result = await call(session, "rank_candidates", {"mode": "established", "limit": 3})
        self.assertEqual([i["id"] for i in result["data"]["items"]], [r["id"] for r in subset.established[:3]])
        self.assertEqual(result["data"]["total_available"], len(subset.established))


class AnalysisTests(unittest.IsolatedAsyncioTestCase):
    paper = {"title": "T", "abstract": "We propose a method. It works well."}

    async def test_summary_quote_must_be_exact(self):
        good = await analysis.summarize(FakeProvider(json.dumps({"summary": "s", "contribution": "c", "evidence_quote": "We propose a method."})), self.paper)
        bad = await analysis.summarize(FakeProvider(json.dumps({"summary": "s", "contribution": "c", "evidence_quote": "Invented."})), self.paper)
        self.assertTrue(good["evidence_verified"]); self.assertFalse(bad["evidence_verified"]); self.assertIsNone(bad["evidence_quote"])

    async def test_no_abstract_no_model_call(self):
        r = await analysis.summarize(None, {"title": "T", "abstract": None})
        self.assertFalse(r["available"])

    async def test_provider_selection(self):
        self.assertIsNone(analysis.make_provider({"llm_provider": "none"}))
        with self.assertRaises(ValueError):
            analysis.make_provider({"llm_provider": "paid-model"})
        with self.assertRaises(analysis.AIDisabled):
            await analysis.ask_json(None, "x", {})



class GroqErrorTests(unittest.IsolatedAsyncioTestCase):
    async def test_tool_use_failed_is_retried_and_reported_without_key(self):
        from researchroots.agent.providers import GroqProvider, ProviderError
        import httpx
        bodies = []
        def handler(request):
            bodies.append(json.loads(request.content))
            err = {"error": {"code": "tool_use_failed", "message": "Failed to call a function. secret-key-123"}}
            return httpx.Response(400, json=err)
        real = httpx.AsyncClient
        with patch.dict(os.environ, {"GROQ_API_KEY": "secret-key-123"}), \
             patch("researchroots.agent.providers.httpx.AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw)):
            with self.assertRaises(ProviderError) as ctx:
                await GroqProvider(retries=0).generate([{"role": "user", "content": "q"}], [])
        self.assertEqual(ctx.exception.kind, "tool_use_failed")
        self.assertIn("HTTP 400 (tool_use_failed)", str(ctx.exception))
        self.assertNotIn("secret-key-123", str(ctx.exception))
        self.assertEqual([b["temperature"] for b in bodies], [0, 0.5])

    async def test_unknown_tool_retry_asks_for_text(self):
        from researchroots.agent.providers import GroqProvider
        import httpx
        bodies = []
        def handler(request):
            bodies.append(json.loads(request.content))
            if len(bodies) == 1:
                return httpx.Response(400, json={"error": {"code": "tool_use_failed", "message": "attempted to call tool 'json' which was not in request.tools"}})
            return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}], "usage": {}})
        real = httpx.AsyncClient
        tools = [{"name": "t", "description": "d", "inputSchema": {"type": "object"}}]
        with patch.dict(os.environ, {"GROQ_API_KEY": "k"}), \
             patch("researchroots.agent.providers.httpx.AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw)):
            history = [{"role": "user", "content": "q"}, {"role": "assistant", "content": "", "calls": [{"id": "c1", "name": "t", "arguments": {"x": 1}}]},
                       {"role": "tool", "name": "t", "call_id": "c1", "content": "{}"}]
            reply = await GroqProvider(retries=0).generate(history, tools)
        self.assertEqual(reply.text, "{}")
        self.assertIn("tools", bodies[0]); self.assertNotIn("tools", bodies[1])
        self.assertTrue(all(m["role"] in ("system", "user", "assistant") and "tool_calls" not in m for m in bodies[1]["messages"]))

class FinalAnswerTests(unittest.IsolatedAsyncioTestCase):
    def test_recover_failed_generation(self):
        from researchroots.agent.providers import recover_generation
        names = {"search_papers"}
        self.assertEqual(recover_generation('to=functions.search_papers <|constrain|>json<|message|>{"query": "hybrid RL"}', names),
                         ("", [{"id": "recovered_search_papers", "name": "search_papers", "arguments": {"query": "hybrid RL"}}]))
        text, calls = recover_generation('{"name": "json", "arguments": {"answer": "a"}}', names)
        self.assertEqual((json.loads(text), calls), ({"answer": "a"}, []))
        self.assertIsNone(recover_generation("not json at all", names))
        self.assertIsNone(recover_generation(None, names))

    async def test_answer_submitted_through_final_answer_tool(self):
        from researchroots.agent.native import run_agent
        from researchroots.agent.providers import MockProvider
        class ToolAnswer(MockProvider):
            seen_tools = []
            async def generate(self, messages, tools):
                self.seen_tools.append([t["name"] for t in tools])
                reply = await super().generate(messages, tools)
                if reply.calls or not reply.text:
                    return reply
                return Reply(text="", calls=[{"id": "f1", "name": "final_answer", "arguments": json.loads(reply.text)}], provider=reply.provider)
        provider = ToolAnswer()
        with tempfile.TemporaryDirectory() as tmp:
            r = await run_agent("Find established candidates", provider, Path(tmp) / "run")
        self.assertEqual(r["metrics"]["status"], "ok")
        self.assertEqual(r["metrics"]["tool_calls"], 2)  # final_answer is not counted as an MCP tool call
        self.assertIn("final_answer", provider.seen_tools[0])

if __name__ == "__main__":
    unittest.main()
