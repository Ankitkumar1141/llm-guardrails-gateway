# LLM Guardrails

LLM Guardrails is a FastAPI application that screens user prompts, checks generated text for sensitive information and reviews answers for potentially fabricated claims. The web interface and REST API report which checks ran, which providers handled the request and whether the answer was released.

[Architecture](#architecture) · [Quick start](#quick-start) · [Configuration](#configuration) · [API](#api) · [Tests](#tests) · [Interface gallery](docs/screenshots/README.md)

## Architecture

The backend uses Python, FastAPI and Pydantic. It sends asynchronous HTTPS requests through HTTPX to Groq, with optional Gemini fallback. The browser interface uses Jinja2, HTML, CSS and JavaScript.

```mermaid
flowchart TD
    P[Prompt] --> I{Input check}
    I -->|Blocked| B[Withhold response]
    I -->|Passed| G[Generate answer]
    G --> O{Output check}
    O -->|Blocked| B
    O -->|Passed| R{Model review}
    R -->|Risk flagged| B
    R -->|Grounded| A[Show answer]
    R -->|Unavailable or invalid| U[Show answer with Unverified warning]
```

1. **[Input checks](app/guardrails/input.py)** reject blank prompts, prompts over 5,000 characters, blocked keywords and known injection or jailbreak phrases. [Text helpers](app/guardrails/text.py) normalize Unicode, remove zero-width characters, match spelling variants and inspect printable Base64 content.
2. **[Output checks](app/guardrails/output.py)** scan the generated text for credentials, sensitive phrases, email addresses, US Social Security numbers and potential payment card numbers. Card detection applies a Luhn checksum to the first matching candidate.
3. **[Answer review](app/guardrails/hallucination.py)** uses a second model call to flag potentially fabricated claims. Pydantic validates the JSON verdict. A risk verdict or explicit provider refusal withholds the answer. If review fails, the user can still read the answer with an **Unverified** warning.

The reviewer has no independent evidence source. It can miss inaccuracies, and pattern checks can miss sensitive data or block harmless prompts. The application has no authentication or rate limiting.

## Quick start

Use Python 3.11 or newer. In PowerShell, run these commands from the project root.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (!(Test-Path .env)) { New-Item -ItemType File -Path .env | Out-Null }
python -m uvicorn app.main:app --reload
```

Open [the web interface](http://127.0.0.1:8000/) or [the interactive API docs](http://127.0.0.1:8000/docs). To generate answers, add a Groq key to `.env` and restart the server.

## Configuration

Add the settings you need to `.env` in the project root, one `NAME=value` per line. Keep this file private. Model names, fallback and timeout use the defaults below when omitted.

| Setting | Default | Purpose |
| --- | --- | --- |
| `GROQ_API_KEY` | Empty | Get a key from [Groq Console](https://console.groq.com/keys) for generation and review. |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Generate the answer. |
| `GROQ_VERIFIER_MODEL` | `openai/gpt-oss-20b` | Review the answer. |
| `GEMINI_API_KEY` | Empty | Add a key from [Google AI Studio](https://aistudio.google.com/apikey) for optional fallback. |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Back up either model call. |
| `ENABLE_FALLBACK` | `true` | Allow fallback when a Gemini key is present. |
| `REQUEST_TIMEOUT` | `30` | HTTPX timeout in seconds per network operation. |

Each stage starts with Groq. A timeout, network failure, HTTP 408, 429 or 5xx allows one Gemini attempt for that stage. If Gemini generates the answer, Groq still gets the first review attempt. Missing credentials, authentication errors, refusals and malformed responses do not trigger a provider switch.

**Privacy and cost** — Gemini may receive the original prompt and, during review, the filtered answer. Set `ENABLE_FALLBACK=false` to keep model calls on Groq. Check each account’s quotas and data terms before use. The app does not enforce a spending limit.

## API

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/` | Open the web interface. |
| GET | `/health` | Check application liveness without contacting a provider. |
| POST | `/generate` | Submit a JSON body with a string field named `prompt`. |

### Request and response

`POST /generate` accepts a JSON object with a required `prompt` string. The input guardrail rejects whitespace-only prompts and prompts longer than 5,000 characters.

| Response fields | Meaning |
| --- | --- |
| `status`, `stage` | Overall outcome and the stage where processing ended |
| `category`, `message` | Classification and a human-readable explanation |
| `response` | Generated text when released, otherwise `null` |
| `provider`, `model` | Generation provider and model, when available |
| `verifier_provider`, `verifier_model` | Review provider and model, when available |
| `verification` | Review verdict or the reason a verdict is missing |

### Outcomes

| Status | HTTP | Meaning |
| --- | --- | --- |
| `success` | 200 | Both filters passed and the reviewer returned `GROUNDED`. |
| `blocked` | 200 | A guardrail or provider withheld the answer. |
| `unverified` | 200 | The answer passed local filters but review was inconclusive or unavailable. |
| `error` | 502 or 503 | Generation failed or the provider needs configuration. |

FastAPI returns HTTP 422 for invalid request bodies.

## Tests

```powershell
python -m unittest -v
```

The [integration tests](tests/test_pipeline.py) use HTTPX mock responses. They cover the UI assets, local blocks, generation, provider fallback, refusal handling and unavailable review. They run offline without spending API quota.

## Project guide

| Path | Responsibility |
| --- | --- |
| [app/main.py](app/main.py) | FastAPI routes and HTTP client lifecycle |
| [app/config.py](app/config.py) | Environment settings and paths |
| [app/guardrails/](app/guardrails/) | Input, output and factuality checks |
| [app/services/llm.py](app/services/llm.py) | Asynchronous HTTPX calls to Groq and Gemini without provider SDKs |
| [app/templates/](app/templates/) and [app/static/](app/static/) | Jinja2 template, CSS and JavaScript |
| [docs/screenshots/](docs/screenshots/README.md) | Interface gallery |
| [requirements.txt](requirements.txt) | Python dependencies |
