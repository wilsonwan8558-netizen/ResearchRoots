"""Compact fallback safety tests. Model outputs here are synthetic software fixtures only."""
import json
from pathlib import Path
import tempfile
import unittest
from researchroots.agent.compact import CompactAssessment,CompactQwen,intent,evidence_sentences,run_compact
from researchroots.agent.providers import ProviderError
from pydantic import ValidationError

class Parsing(unittest.TestCase):
    def test_explicit_intents_and_generic_routing(self):
        self.assertEqual(intent('Use get_references for W123'),'get_references')
        self.assertEqual(intent('Find an emerging candidate'),'rank_candidates')
    def test_quotes_remain_exact_source_spans(self):
        text='A source sentence with exact evidence. Another source sentence describing limits.'
        self.assertTrue(all(s in text for s in evidence_sentences(text)))
        self.assertEqual(evidence_sentences(''),[])
    def test_minimal_schema_rejects_placeholder_only_prose(self):
        with self.assertRaises(ValidationError):CompactAssessment.model_validate({'category':'unknown','contribution':'unknown','methodology':'0','foundational':'0','evidence_index':0,'supported':False})
    def test_nonlocal_backend_rejected(self):
        with self.assertRaises(ValueError):CompactQwen(base_url='https://paid.example.com')

class FailingFixture:
    name='synthetic-failing-fixture';model='synthetic-no-model'
    async def assess(self,*args):raise ProviderError('unavailable','Synthetic unit-test failure; not a real provider result')

class Safety(unittest.IsolatedAsyncioTestCase):
    async def test_degradation_cannot_be_semantic_answer(self):
        with tempfile.TemporaryDirectory() as d:
            r=await run_compact('Find an established candidate and inspect its contribution.',FailingFixture(),d)
            self.assertIsNone(r['answer']);self.assertEqual(r['metrics']['status'],'degraded')
            self.assertTrue(r['degraded_result']['rankings']['provenance']['offline'])
            self.assertTrue(r['degraded_result']['rankings']['items'])
    async def test_unknown_paper_abstains_without_model(self):
        with tempfile.TemporaryDirectory() as d:
            r=await run_compact('Use get_paper_details for W0.',FailingFixture(),d)
            self.assertTrue(r['answer']['abstained']);self.assertEqual(r['metrics']['model_calls'],0)
    async def test_history_report_withholds_semantic_judgment(self):
        from researchroots.data import load_snapshot
        paper=next(p for p in load_snapshot().papers.values() if p.counts_by_year)
        with tempfile.TemporaryDirectory() as d:
            r=await run_compact('Use get_citation_history for '+paper.id,FailingFixture(),d)
            self.assertIsNotNone(r['answer']);self.assertTrue(r['answer']['abstained'])
            self.assertIn('annual citation incidence',r['answer']['answer']);self.assertEqual(r['metrics']['model_calls'],0)
