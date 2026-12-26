"""Async chat completions over HTTP. Each stage starts with Groq."""
from dataclasses import dataclass

import httpx
from pydantic import BaseModel

from app.config import Settings

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"


@dataclass(frozen=True)
class Completion:
    provider: str
    model: str
    text: str


class ModelError(Exception):
    """Only expose application-defined messages to the browser."""

    def __init__(self, provider, category, message):
        super().__init__(message)
        self.provider = provider
        self.category = category


def parse_completion(response, provider, model):
    if response.status_code in (401, 403):
        raise ModelError(provider, "CONFIGURATION", f"Check {provider} credentials and access.")
    if not response.is_success:
        raise ModelError(provider, "PROVIDER_ERROR", f"{provider} rejected the request.")
    try:
        choice = response.json()["choices"][0]
        message = choice.get("message") or {}
        if choice.get("finish_reason") in ("content_filter", "safety") or message.get("refusal"):
            raise ModelError(provider, "PROVIDER_REFUSAL", f"{provider} declined the request.")
        text = message["content"]
        if choice.get("finish_reason") != "stop" or not isinstance(text, str) or not text.strip():
            raise ValueError
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        raise ModelError(provider, "INVALID_RESPONSE", f"{provider} returned an incomplete or invalid response.") from None
    return Completion(provider, model, text)


class LLMService:
    def __init__(self, client: httpx.AsyncClient, settings: Settings):
        self.client = client
        self.settings = settings

    async def complete(self, messages: list[dict], *, schema: type[BaseModel] | None = None) -> Completion:
        config = self.settings
        primary = config.verifier_model if schema else config.generation_model
        providers = [("Groq", GROQ_URL, config.groq_key, primary)]
        if config.fallback and config.gemini_key:
            providers.append(("Gemini", GEMINI_URL, config.gemini_key, config.backup_model))

        for provider, url, key, model in providers:
            if not key:
                raise ModelError(provider, "CONFIGURATION", f"Set {provider.upper()}_API_KEY in .env.")
            body = {"model": model, "messages": messages, "max_tokens": 1024 if schema else 2048}
            if provider == "Groq" and model.startswith("openai/gpt-oss-"):
                body["reasoning_effort"] = "low"
            if schema:
                body["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {"name": "review", "strict": True, "schema": schema.model_json_schema()},
                }
            try:
                response = await self.client.post(
                    url, headers={"Authorization": f"Bearer {key}"},
                    json=body, timeout=config.timeout,
                )
            except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError):
                continue
            except httpx.HTTPError:
                raise ModelError(provider, "PROVIDER_ERROR", f"Could not contact {provider}.") from None

            # Never send authentication errors, refusals or invalid requests to another provider.
            if response.status_code in (408, 429) or response.status_code >= 500:
                continue
            return parse_completion(response, provider, model)

        raise ModelError(provider, "UNAVAILABLE", "Model service unavailable. Please try again later.")
