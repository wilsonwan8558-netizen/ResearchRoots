"""All records in this file are synthetic unit-test fixtures, not research evidence."""
from datetime import date
import io
import json
from pathlib import Path
import tempfile
import unittest
from urllib.error import HTTPError, URLError
from researchroots.data.openalex import OpenAlexClient, RetrievalError
from researchroots.ranking.graph import build_graph,analyze_graph,pagerank
from researchroots.models import parse_work,deduplicate,abstract_text,doi_id
from researchroots.ranking.ranking import DEFAULT,annual_growth,log_normalize,rank_papers,score_components,validate_config

FIXTURE=json.loads((Path(__file__).parent/"fixtures/synthetic_work.json").read_text())


def work(oid,cites=12,published="2024-01-01",refs=None,doi=None):
    return parse_work(dict(FIXTURE,id=f"https://openalex.org/W{oid}",title=f"SYNTHETIC {oid}",
                           cited_by_count=cites,publication_date=published,referenced_works=refs or [],doi=doi))


class ParsingTests(unittest.TestCase):
    def test_parse_fields(self):
        p=parse_work(FIXTURE)
        self.assertEqual(p.abstract,"Synthetic abstract")
        self.assertEqual(p.authors[0]["name"],"Synthetic Author")
        self.assertEqual(p.citation_count,12)
        self.assertEqual(len(p.referenced_works),1)

    def test_missing_is_not_zero(self):
        p=parse_work({"id":"W123"})
        self.assertIsNone(p.citation_count)
        self.assertIsNone(p.abstract)
        self.assertIsNone(p.publication_date)
        self.assertFalse(p.references_available)

    def test_invalid_fields(self):
        p=parse_work(dict(FIXTURE,cited_by_count=-1,publication_date="2024-02-31"))
        self.assertIsNone(p.citation_count)
        self.assertIsNone(p.publication_date)
        with self.assertRaises(ValueError): parse_work({"title":"no identifiers"})

    def test_abstract_repeated_tokens(self):
        self.assertEqual(abstract_text({"A":[0,2],"B":[1]}),"A B A")

    def test_doi_normalization(self):
        self.assertEqual(doi_id("DOI:10.9999/ABC"),"https://doi.org/10.9999/abc")

    def test_dedup_doi_aliases(self):
        a=work(1,doi="https://doi.org/10.9999/synthetic")
        b=work(2,doi="https://doi.org/10.9999/synthetic")
        result=deduplicate([a,b,a])
        self.assertEqual(len(result),1)
        self.assertEqual(set(result[0].aliases),{a.id,b.id,a.doi})

    def test_transitive_dedup(self):
        a=work(1,doi="https://doi.org/10.9999/x")
        b=work(1,doi="https://doi.org/10.9999/y")
        c=work(2,doi="https://doi.org/10.9999/y")
        self.assertEqual(len(deduplicate([a,b,c])),1)
        self.assertEqual(len(deduplicate(deduplicate([a,b])+[c])),1)

    def test_dedup_newest_whole_snapshot(self):
        a=work(1,cites=100)
        b=work(1,cites=12)
        b.source_updated_date="2026-01-01"
        self.assertEqual(deduplicate([a,b])[0].citation_count,12)


class GraphTests(unittest.TestCase):
    def test_pagerank_independent_of_insertion_order(self):
        import networkx as nx
        a=nx.DiGraph();a.add_edges_from([("x","y"),("z","y"),("y","x")])
        b=nx.DiGraph();b.add_edges_from(reversed(list(a.edges())))
        self.assertEqual(pagerank(a),pagerank(b))

    def test_cited_work_receives_rank(self):
        a=work(1,refs=["W2"]); b=work(2)
        g=build_graph([a,b]); rank,stats=analyze_graph(g,[a,b])
        self.assertTrue(g.has_edge(a.id,b.id))
        self.assertFalse(g.has_edge(b.id,a.id))
        self.assertGreater(rank[b.id],rank[a.id])
        # Analytic two-node PageRank with uniform dangling redistribution.
        self.assertAlmostEqual(rank[b.id],.6491228070175,places=10)
        self.assertEqual(stats["reference_edge_coverage"],1)

    def test_external_stub_and_missing_refs(self):
        a=work(1,refs=["W2"])
        b=parse_work({"id":"W3"})
        g=build_graph([a,b]); _,s=analyze_graph(g,[a,b])
        self.assertFalse(g.nodes["https://openalex.org/W2"]["retrieved"])
        self.assertEqual(s["external_reference_nodes"],1)
        self.assertEqual(s["papers_missing_reference_field"],1)
        self.assertEqual(s["reference_edge_coverage"],0)

    def test_alias_reference_resolves(self):
        a=work(1,refs=["W3"])
        b=work(2); b.aliases.append("https://openalex.org/W3")
        g=build_graph([a,b])
        self.assertTrue(g.has_edge(a.id,b.id))
        self.assertEqual(len(g),2)

    def test_self_references_and_empty(self):
        a=work(1,refs=["W1"])
        g=build_graph([a]); self.assertEqual(g.number_of_edges(),0)
        self.assertEqual(g.graph["self_references_omitted"],1)
        self.assertEqual(pagerank(build_graph([])),{})


class RankingTests(unittest.TestCase):
    def test_family_diagnostics_do_not_confirm_ambiguous_names(self):
        from researchroots.ranking.diagnostics import inspect_families
        p=work(1);p.title="Synthetic Mind Dreamer example"
        self.assertEqual(inspect_families([p],[],[])["Dreamer"][0]["match_kind"],"ambiguous_name_only")

    def test_log_normalization(self):
        result=log_normalize({"a":0,"b":9,"c":None})
        self.assertEqual(result,{"a":0.,"b":1.,"c":None})

    def test_missing_component_weight_redistribution(self):
        score,weights=score_components({"a":1.,"b":None},{"a":.4,"b":.6})
        self.assertEqual(score,1.)
        self.assertEqual(weights,{"a":1.})

    def test_annualized_impact_not_growth(self):
        p=work(1,cites=12,published="2024-01-01")
        e,m,rows=rank_papers([p],{p.id:1.},date(2026,1,1))
        self.assertAlmostEqual(rows[0]["raw"]["annualized_impact"],12/(731/365.25))
        self.assertIsNone(rows[0]["raw"]["historical_growth"])

    def test_growth_requires_two_observed_complete_years(self):
        p=parse_work(FIXTURE)
        self.assertEqual(annual_growth(p,date(2025,12,1)),1.)
        self.assertIsNone(annual_growth(p,date(2026,12,1)))
        p.counts_by_year.append({"year":2025,"cited_by_count":0})
        self.assertEqual(annual_growth(p,date(2026,12,1)),-1.)

    def test_formula_and_stable_ties(self):
        a=work(1,cites=10); b=work(2,cites=0)
        e,_,_=rank_papers([a,b],{a.id:.75,b.id:.25},date(2026,1,1))
        self.assertEqual(e[0]["id"],a.id)
        r=e[0]
        self.assertAlmostEqual(r["established"]["score"],sum(r["established"]["normalized_components"][k]*w for k,w in r["established"]["effective_weights"].items()))

    def test_missing_dates_future_and_age_cutoff(self):
        papers=[work(1,published=None),work(2,published="2099-01-01"),work(3,published="2000-01-01")]
        e,m,_=rank_papers(papers,{},date(2026,1,1))
        self.assertEqual(len(e),2)
        self.assertEqual(m,[])

    def test_config_validation(self):
        with self.assertRaises(ValueError): validate_config(dict(DEFAULT,age_floor_years=0))
        with self.assertRaises(ValueError): validate_config(dict(DEFAULT,established_weights={"fake":1}))


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    @staticmethod
    def response(body):
        return io.BytesIO(json.dumps(body).encode())

    def test_online_then_offline_no_credentials_leaked(self):
        def online(request,timeout):
            self.assertIn("Authorization",request.headers)
            self.assertNotIn("secret",request.full_url)
            return self.response({"results":[FIXTURE],"meta":{}})
        client=OpenAlexClient(self.tmp.name,api_key="secret",opener=online,sleep=lambda _:None)
        client.fetch({"search":"synthetic"})
        self.assertEqual(client.requests,1)
        def blocked(*a,**kw): raise AssertionError("network used offline")
        replay=OpenAlexClient(self.tmp.name,offline=True,opener=blocked)
        self.assertEqual(len(replay.fetch({"search":"synthetic"})["results"]),1)
        self.assertEqual(replay.cache_hits,1)
        text=next(Path(self.tmp.name).glob("*.json")).read_text()
        self.assertNotIn("secret",text)

    def test_offline_miss(self):
        with self.assertRaises(RetrievalError):
            OpenAlexClient(self.tmp.name,offline=True).fetch({"search":"missing"})

    def test_integrity_detects_corruption(self):
        c=OpenAlexClient(self.tmp.name,opener=lambda *a,**k:self.response({"results":[]}),sleep=lambda _:None)
        c.fetch({"search":"synthetic"})
        f=next(Path(self.tmp.name).glob("*.json")); d=json.loads(f.read_text());d["response"]["results"]=[{}];f.write_text(json.dumps(d))
        with self.assertRaises(RetrievalError): c.fetch({"search":"synthetic"})

    def test_rate_limit_retry_and_budget(self):
        attempts=[]; sleeps=[]
        def limited(req,timeout):
            attempts.append(1)
            if len(attempts)==1: raise HTTPError(req.full_url,429,"rate limited",{"Retry-After":"2"},None)
            return self.response({"results":[]})
        c=OpenAlexClient(self.tmp.name,opener=limited,sleep=sleeps.append)
        c.fetch({"search":"synthetic"})
        self.assertEqual(c.requests,2); self.assertIn(2,sleeps)
        c.max_requests=2
        with self.assertRaises(RetrievalError): c.fetch({"search":"new"})

    def test_auth_failure_not_retried(self):
        def denied(req,timeout): raise HTTPError(req.full_url,401,"denied",{},None)
        c=OpenAlexClient(self.tmp.name,opener=denied,sleep=lambda _:None)
        with self.assertRaises(RetrievalError): c.fetch({})
        self.assertEqual(c.requests,1)

    def test_network_retry_exhaustion(self):
        def failed(*a,**k): raise URLError("synthetic network failure")
        c=OpenAlexClient(self.tmp.name,opener=failed,retries=1,sleep=lambda _:None)
        with self.assertRaises(RetrievalError): c.fetch({})
        self.assertEqual(c.requests,2)

    def test_pagination_with_key_and_offline_replay(self):
        seen=[]
        def pages(req,timeout):
            seen.append(req.full_url)
            return self.response({"results":[FIXTURE],"meta":{"next_cursor":"next" if len(seen)==1 else None}})
        c=OpenAlexClient(self.tmp.name,api_key="unit-test-only",opener=pages,sleep=lambda _:None)
        self.assertEqual(len(list(c.pages("synthetic"))),2)
        self.assertIn("cursor=%2A",seen[0])
        self.assertIn("cursor=next",seen[1])
        offline=OpenAlexClient(self.tmp.name,api_key="",offline=True)
        self.assertEqual(len(list(offline.pages("synthetic"))),2)

    def test_anonymous_stops_before_cursor(self):
        c=OpenAlexClient(self.tmp.name,api_key="",opener=lambda *a,**k:self.response({"results":[FIXTURE],"meta":{"next_cursor":"next"}}),sleep=lambda _:None)
        self.assertEqual(len(list(c.pages("synthetic"))),1)
        self.assertEqual(c.requests,1)
        replay=OpenAlexClient(self.tmp.name,api_key="",offline=True)
        self.assertEqual(len(list(replay.pages("synthetic"))),1)

    def test_query_scope_and_phrase_not_named_papers(self):
        urls=[]
        def fetch(req,timeout):
            urls.append(req.full_url)
            return self.response({"results":[],"meta":{}})
        c=OpenAlexClient(self.tmp.name,opener=fetch,sleep=lambda _:None)
        list(c.pages("a synthetic topic"))
        from urllib.parse import urlparse,parse_qs
        params=parse_qs(urlparse(urls[0]).query)
        self.assertEqual(params["search.title_and_abstract"],['"a synthetic topic"'])


if __name__=="__main__": unittest.main()
