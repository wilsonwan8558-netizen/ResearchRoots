"""Gemini free-tier limiter: synthetic limits, never real credentials or network."""
import asyncio
import os
import unittest
from unittest.mock import patch
from researchroots.agent.providers import GeminiProvider, ProviderError
from researchroots.agent.quota import QuotaBlocked, RateLimiter


class QuotaTests(unittest.TestCase):
    def test_daily_limit_blocks(self):
        lim = RateLimiter(rpm=10, tpm=1000, rpd=2)
        asyncio.run(lim.reserve(10)); asyncio.run(lim.reserve(10))
        with self.assertRaises(QuotaBlocked):
            asyncio.run(lim.reserve(10))

    def test_minute_limit_waits_then_gives_up(self):
        lim = RateLimiter(rpm=1, tpm=1000, rpd=100)
        asyncio.run(lim.reserve(10))
        with self.assertRaises(QuotaBlocked):
            asyncio.run(lim.reserve(10, max_wait=0))

    def test_oversized_request_blocks(self):
        with self.assertRaises(QuotaBlocked):
            asyncio.run(RateLimiter(rpm=10, tpm=100, rpd=100).reserve(500))

    def test_api_quota_error_pauses_further_calls(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "FAKE_UNIT_TEST_KEY"}, clear=True):
            p = GeminiProvider(model="unit-test-model")
        calls = []
        async def request(url, body, headers):
            calls.append(1); await p.before_request(body)
            raise ProviderError("rate_limit", "provider HTTP 429 (RESOURCE_EXHAUSTED)")
        with patch.object(p, "request", request):
            with self.assertRaises(ProviderError):
                asyncio.run(p.generate([{"role": "user", "content": "q"}], []))
        with self.assertRaises(ProviderError) as caught:
            asyncio.run(p.before_request({"contents": []}))
        self.assertEqual(caught.exception.kind, "quota_exhausted"); self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
