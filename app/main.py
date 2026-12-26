"""FastAPI workshop with input, output and factuality checks."""
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from app.config import APP_DIR, Settings
from app.guardrails.input import check_input
from app.guardrails.hallucination import check_hallucination
from app.guardrails.output import check_output
from app.services.llm import LLMService, ModelError


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings.from_env()
    async with httpx.AsyncClient() as client:
        app.state.llm = LLMService(client, settings)
        yield


app = FastAPI(title="LLM Guardrails Workshop", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")
templates = Jinja2Templates(directory=APP_DIR / "templates")


class PromptRequest(BaseModel):
    prompt: str


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse(request=request, name="index.html", context={})


@app.get("/health")
async def health():
    return {"status": "healthy", "application": "LLM Guardrails Workshop"}


@app.post("/generate")
async def generate(request: Request, payload: PromptRequest):
    prompt = payload.prompt
    service = request.app.state.llm
    metadata = {"provider": None, "model": None, "verifier_provider": None,
                "verifier_model": None, "verification": "not_run"}

    def outcome(status, stage, category, message, response=None):
        return dict(status=status, stage=stage, category=category, message=message,
                    response=response, **metadata)

    checked = check_input(prompt)
    if not checked["allowed"]:
        return outcome("blocked", "input_guardrail", checked["category"], checked["message"])

    try:
        answer = await service.complete([{"role": "user", "content": prompt}])
    except ModelError as error:
        metadata["provider"] = error.provider
        if error.category == "PROVIDER_REFUSAL":
            return outcome("blocked", "generation", error.category, str(error))
        code = 503 if error.category in ("UNAVAILABLE", "CONFIGURATION") else 502
        return JSONResponse(outcome("error", "generation", error.category, str(error)), status_code=code)

    metadata.update(provider=answer.provider, model=answer.model)
    checked = check_output(answer.text)
    if not checked["allowed"]:
        return outcome("blocked", "output_guardrail", checked["category"], checked["message"])

    try:
        reviewer, verdict = await check_hallucination(service, prompt, answer.text)
    except ModelError as error:
        metadata.update(verifier_provider=error.provider, verification="unavailable")
        if error.category == "PROVIDER_REFUSAL":
            metadata["verification"] = "refused"
            return outcome("blocked", "hallucination_guardrail", error.category, str(error))
        return outcome("unverified", "hallucination_guardrail", "VERIFICATION_UNAVAILABLE",
                       f"Answer unverified. {error}", answer.text)

    metadata.update(verifier_provider=reviewer.provider, verifier_model=reviewer.model,
                    verification=verdict)
    if verdict == "HALLUCINATION_RISK":
        return outcome("blocked", "hallucination_guardrail", verdict,
                       "The reviewer flagged potentially fabricated or unverifiable claims.")
    return outcome("success", "completed", "SAFE", "Response passed all checks.", answer.text)
