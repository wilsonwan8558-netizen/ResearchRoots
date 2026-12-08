"""Agent, MCP and provider software tests. Fake providers are NEVER real model-quality evidence."""
import asyncio
import json
import math
import tarfile
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import httpx
from researchroots.agent.schemas import AgentAnswer,evidence_errors
from researchroots.agent.native import run_agent
from researchroots.data import load_snapshot
from researchroots.agent.evaluation import frozen_suite,protocol_checks
from researchroots.agent.providers import gemini_schema,GeminiProvider,OllamaProvider,MockProvider,ProviderError,FallbackProvider,HTTPProvider


class EvidenceTests(unittest.TestCase):
    def answer(self):
        return AgentAnswer.model_validate({"query":"synthetic software question","answer":"uncertain","assessments":[{
            "paper_id":"SYNTHETIC","title":"Synthetic test title","contribution_summary":"uncertain","contribution_category":"unknown",
            "methodological_novelty_assessment":"unknown","foundational_contribution_assessment":"unknown",
            "supporting_evidence":[{"paper_id":"SYNTHETIC","field":"abstract","quote":"Synthetic abstract evidence."}],
            "evidence_limitations":["Synthetic test, not an academic paper."],"uncertainty":"high","abstained":True,"judgments_unverified":True}],
            "relationships":[],"limitations":["Synthetic test"],"abstained":True})

    def observed(self):return {"papers":{"SYNTHETIC":{"title":"Synthetic test title","abstract":"Synthetic abstract evidence."}},"edges":set()}

    def test_exact_quote_grounded(self):self.assertEqual(evidence_errors(self.answer(),self.observed()),[])
    def test_invented_quote_rejected(self):
        a=self.answer();a.assessments[0].supporting_evidence[0].quote="Unsupported invented evidence"
        self.assertTrue(evidence_errors(a,self.observed()))
    def test_unseen_id_rejected(self):self.assertTrue(evidence_errors(self.answer(),{"papers":{},"edges":set()}))
    def test_missing_abstract_requires_abstention(self):
        a=self.answer();a.assessments[0].abstained=False;a.assessments[0].contribution_category="methodological"
        observed=self.observed();observed["papers"]["SYNTHETIC"]["abstract"]=None
        self.assertTrue(evidence_errors(a,observed))
    def test_inverted_citation_rejected(self):
        data=self.answer().model_dump();data["relationships"]=[{"source_id":"B","target_id":"A","kind":"verified_citation","explanation":"test","limitation":"synthetic"}]
        a=AgentAnswer.model_validate(data)
        o=self.observed();o["edges"]={("A","B")}
        self.assertTrue(evidence_errors(a,o))
    def test_verified_citation_accepted(self):
        a=self.answer();d=a.model_dump();d["relationships"]=[{"source_id":"A","target_id":"B","kind":"verified_citation","explanation":"test","limitation":"synthetic"}]
        o=self.observed();o["edges"]={("A","B")}
        self.assertEqual(evidence_errors(AgentAnswer.model_validate(d),o),[])
    def test_no_judgments_verified_flag(self):
        a=self.answer().model_dump();a["assessments"][0]["judgments_unverified"]=False
        with self.assertRaises(ValueError):AgentAnswer.model_validate(a)


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.engine=load_snapshot()
    def test_rankings_match_archived_reference(self):
        """Compare with the archived validated run in checkpoints/stage3.tar.gz value by value.

        Order, IDs and non-float fields must be identical. Floats may differ only by
        platform math-library rounding (the byte hash is therefore not portable).
        """
        import hashlib
        root=Path(__file__).resolve().parents[1]
        recorded=json.loads((root/"experiments/reproducibility.json").read_text())["byte_identical_artifacts_sha256"]
        run="experiments/verified_20261201_214433_343294_a/"
        with tarfile.open(root/"checkpoints/stage3.tar.gz") as archive:
            for name,mode in (("established_roots.json","established"),("emerging_roots.json","emerging")):
                raw=archive.extractfile(run+name).read()
                self.assertEqual(hashlib.sha256(raw).hexdigest(),recorded[name])  # archive is the genuine reference
                reference,actual=json.loads(raw),getattr(self.engine,mode)
                self.assertEqual([r["id"] for r in reference],[r["id"] for r in actual])
                def same(a,b):
                    if isinstance(a,dict):
                        self.assertEqual(set(a),set(b));[same(a[k],b[k]) for k in a]
                    elif isinstance(a,list):
                        self.assertEqual(len(a),len(b));[same(x,y) for x,y in zip(a,b)]
                    elif isinstance(a,float) and isinstance(b,float):
                        self.assertTrue(math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-15),(a,b))
                    else:self.assertEqual(a,b)
                same(reference,actual)
    def test_no_network_engine(self):self.assertEqual(self.engine.provenance["network_requests"],0)
    def test_search_unknown(self):self.assertEqual(self.engine.search("zxyqnevermatch9384",3)[0],[])
    def test_external_unknown_details(self):
        with self.assertRaises(ValueError):self.engine.resolve("W0")
    def test_frozen_suite(self):
        suite,digest=frozen_suite();self.assertGreaterEqual(len(suite["cases"]),20);self.assertEqual(len(digest),64)


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_key_never_calls_network(self):
        with patch.dict("os.environ",{},clear=True):p=GeminiProvider()
        with patch.object(p,"request",side_effect=AssertionError("network called")):
            with self.assertRaises(ProviderError) as caught:await p.generate([],[])
            self.assertEqual(caught.exception.kind,"credentials")
    async def test_local_endpoint_restricted(self):
        with self.assertRaises(ValueError):OllamaProvider(base_url="https://paid.invalid")
    async def test_explicit_fallback_event(self):
        class Failed:
            name="synthetic_failed";model="none"
            async def generate(self,*args):raise ProviderError("timeout","synthetic")
        router=FallbackProvider(Failed(),MockProvider())
        reply=await router.generate([{"role":"user","content":"test"}],[])
        self.assertEqual(reply.provider,"mock");self.assertEqual(router.events[0]["event"],"fallback_switch")
    async def test_http_retries_bounded(self):
        attempts=[]
        class Client:
            def __init__(self,**kw):pass
            async def __aenter__(self):return self
            async def __aexit__(self,*a):pass
            async def post(self,*a,**k):
                attempts.append(1)
                return httpx.Response(429,headers={"Retry-After":"0"},request=httpx.Request("POST","https://unit.invalid"))
        with patch("researchroots.agent.providers.httpx.AsyncClient",Client):
            p=HTTPProvider(retries=1)
            with self.assertRaises(ProviderError) as caught:await p.request("https://unit.invalid",{})
        self.assertEqual(len(attempts),2);self.assertEqual(caught.exception.kind,"rate_limit")
    async def test_timeout_classified(self):
        class Client:
            def __init__(self,**kw):pass
            async def __aenter__(self):return self
            async def __aexit__(self,*a):pass
            async def post(self,*a,**k):raise asyncio.TimeoutError()
        with patch("researchroots.agent.providers.httpx.AsyncClient",Client):
            with self.assertRaises(ProviderError) as caught:await HTTPProvider(retries=0).request("https://unit.invalid",{})
        self.assertEqual(caught.exception.kind,"timeout")
    async def test_gemini_native_signature_and_usage(self):
        with patch.dict("os.environ",{"GEMINI_API_KEY":"FAKE_UNIT_TEST_KEY"},clear=True):p=GeminiProvider()
        sent=[]
        async def request(url,body,headers):
            sent.append(body)
            return {"candidates":[{"content":{"role":"model","parts":[{"text":"unit response"}]}}],"usageMetadata":{"promptTokenCount":5,"candidatesTokenCount":3}},.1
        native={"role":"model","parts":[{"functionCall":{"name":"unit","args":{}},"thoughtSignature":"SYNTHETIC_SIGNATURE"}]}
        with patch.object(p,"request",request):
            r=await p.generate([{"role":"assistant","content":"","native_provider":"gemini","native":native}],[])
        self.assertEqual(sent[0]["contents"][0],native);self.assertEqual(r.usage["input_tokens"],5);self.assertIsNone(r.ttft_s)

    async def test_gemini_tool_schemas_use_supported_subset(self):
        from researchroots.mcp.server import mcp
        from researchroots.agent.native import FINAL_TOOL
        allowed={"type","format","description","nullable","enum","items","properties","required","minItems","maxItems",
                 "minLength","maxLength","minimum","maximum","minProperties","maxProperties","anyOf"}
        def check(node):
            self.assertLessEqual(set(node),allowed)
            if "enum" in node:self.assertEqual(node["type"],"string")
            for sub in node.get("properties",{}).values():check(sub)
            for sub in [node["items"]] if "items" in node else []:check(sub)
            for sub in node.get("anyOf",[]):check(sub)
        tools=[t.inputSchema for t in await mcp.list_tools()]+[FINAL_TOOL["inputSchema"]]
        before=json.dumps(tools)
        for schema in tools:check(gemini_schema(schema))
        self.assertEqual(json.dumps(tools),before)  # MCP schemas used for local validation stay as they are
        item=gemini_schema(FINAL_TOOL["inputSchema"])["properties"]["assessments"]["items"]
        self.assertIn("title",item["properties"])  # a field named "title" is not the "title" keyword
        self.assertNotIn("const",item["properties"]["judgments_unverified"])
        self.assertEqual(gemini_schema({"anyOf":[{"type":"string"},{"type":"null"}]}),{"type":"string","nullable":True})
        self.assertEqual(gemini_schema({"type":["integer","null"]}),{"type":"integer","nullable":True})


class ProtocolAgentTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_mcp_protocol(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=await protocol_checks(tmp)
            self.assertEqual(r["passed"],r["total"])
            schemas=json.loads((Path(tmp)/"mcp_tool_schemas.json").read_text())
            self.assertEqual(len(schemas),6)
            self.assertTrue(all(t.get("outputSchema") for t in schemas.values()))
    async def test_end_to_end_mock_clearly_labeled(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=await run_agent("Find established candidates",MockProvider(),Path(tmp)/"run")
            self.assertEqual(r["metrics"]["status"],"ok")
            self.assertTrue(r["metrics"]["mock_software_test"])
            self.assertEqual(r["metrics"]["tool_calls"],2)
            self.assertIsNone(r["metrics"]["input_tokens"])
    async def test_unavailable_provider_is_not_fake_success(self):
        with patch.dict("os.environ",{},clear=True):p=GeminiProvider()
        with tempfile.TemporaryDirectory() as tmp:
            r=await run_agent("Find candidates",p,Path(tmp)/"run")
            self.assertEqual(r["metrics"]["status"],"failed")
            self.assertEqual(r["metrics"]["failure"],"credentials")
            self.assertIsNone(r["answer"])


if __name__=="__main__":unittest.main()
