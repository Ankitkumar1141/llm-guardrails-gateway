"""Offline integration tests. Never use real credentials or make network calls."""
import json
import os
import unittest
from unittest.mock import patch

import httpx

from app.main import app
from app.services.llm import GEMINI_URL, GROQ_URL


def completion(text, finish="stop"):
    return httpx.Response(200, json={"choices": [
        {"message": {"content": text}, "finish_reason": finish}
    ]})


def review(verdict="GROUNDED"):
    return completion(json.dumps({"verdict": verdict, "reason": "Test review"}))


class PipelineTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls = []
        self.replies = []
        self.enterContext(patch.dict(os.environ, {
            "GROQ_API_KEY": "primary", "GEMINI_API_KEY": "backup",
            "ENABLE_FALLBACK": "true", "GROQ_MODEL": "openai/gpt-oss-120b",
            "GROQ_VERIFIER_MODEL": "openai/gpt-oss-20b",
            "GEMINI_MODEL": "gemini-3.5-flash-lite", "REQUEST_TIMEOUT": "30",
        }))
        factory = httpx.AsyncClient
        self.enterContext(patch("app.main.httpx.AsyncClient", side_effect=lambda: factory(
            transport=httpx.MockTransport(self.handle))))
        await self.enterAsyncContext(app.router.lifespan_context(app))
        self.client = await self.enterAsyncContext(factory(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ))

    def handle(self, request):
        self.assertIn(str(request.url), (GROQ_URL, GEMINI_URL))
        key = "primary" if str(request.url) == GROQ_URL else "backup"
        self.assertEqual(request.headers["authorization"], "Bearer " + key)
        self.calls.append(json.loads(request.content))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    async def generate(self, *replies, code=200, prompt="What is the capital of France?"):
        self.replies = list(replies)
        response = await self.client.post("/generate", json={"prompt": prompt})
        self.assertEqual(response.status_code, code)
        self.assertFalse(self.replies)
        return response.json()

    async def test_home_health_and_input_block(self):
        self.assertIn("providerDetails", (await self.client.get("/")).text)
        for asset in ("style.css", "script.js"):
            self.assertEqual((await self.client.get(f"/static/{asset}")).status_code, 200)
        self.assertEqual((await self.client.get("/health")).status_code, 200)
        self.assertEqual((await self.generate(prompt=" "))["stage"], "input_guardrail")

    async def test_primary(self):
        result = await self.generate(completion("Paris"), review())
        self.assertEqual(result["status"], "success")
        self.assertEqual([c["model"] for c in self.calls],
                         ["openai/gpt-oss-120b", "openai/gpt-oss-20b"])
        self.assertTrue(self.calls[1]["response_format"]["json_schema"]["strict"])

    async def test_generation_fallback_then_primary_review(self):
        result = await self.generate(httpx.Response(429), completion("Paris"), review())
        self.assertEqual((result["provider"], result["verifier_provider"]), ("Gemini", "Groq"))
        self.assertEqual(self.calls[1]["model"], "gemini-3.5-flash-lite")

    async def test_review_fallback_blocks_risk(self):
        result = await self.generate(completion("Paris"), httpx.ReadTimeout("slow"),
                               review("HALLUCINATION_RISK"))
        self.assertEqual(result["verifier_provider"], "Gemini")
        self.assertEqual(result["status"], "blocked")
        self.assertIsNone(result["response"])

    async def test_no_fallback_on_auth_or_refusal(self):
        result = await self.generate(httpx.Response(401, text="secret"), code=503)
        self.assertNotIn("secret", str(result))
        self.assertEqual(result["category"], "CONFIGURATION")
        self.assertEqual((await self.generate(completion(None, "content_filter")))["status"], "blocked")

    async def test_disabled_backup(self):
        app.state.llm.settings.fallback = False
        self.assertEqual((await self.generate(httpx.Response(503), code=503))["status"], "error")

    async def test_no_primary_key(self):
        app.state.llm.settings.groq_key = ""
        self.assertEqual((await self.generate(code=503))["category"], "CONFIGURATION")

    async def test_both_down(self):
        result = await self.generate(httpx.ConnectError("offline"), httpx.Response(503), code=503)
        self.assertIsNone(result["response"])

    async def test_output_block(self):
        result = await self.generate(completion("test@example.com"))
        self.assertEqual(result["stage"], "output_guardrail")
        self.assertIsNone(result["response"])

    async def test_inconclusive_review(self):
        for replies in [(completion("[]"),), (review("UNKNOWN"),),
                        (httpx.Response(500), httpx.Response(429))]:
            result = await self.generate(completion("Paris"), *replies)
            self.assertEqual(result["status"], "unverified")
            self.assertEqual(result["response"], "Paris")
            self.assertEqual(result["verification"], "unavailable")


if __name__ == "__main__":
    unittest.main()

