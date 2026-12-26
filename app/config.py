"""Application paths and environment settings."""
import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field

APP_DIR = Path(__file__).resolve().parent
ENV_FILE = APP_DIR.parent / ".env"


class Settings(BaseModel):
    groq_key: str = Field(repr=False)
    gemini_key: str = Field(repr=False)
    generation_model: str
    verifier_model: str
    backup_model: str
    fallback: bool
    timeout: float = Field(gt=0, allow_inf_nan=False)

    @classmethod
    def from_env(cls):
        load_dotenv(ENV_FILE)
        return cls(
            groq_key=os.getenv("GROQ_API_KEY", "").strip(),
            gemini_key=os.getenv("GEMINI_API_KEY", "").strip(),
            generation_model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
            verifier_model=os.getenv("GROQ_VERIFIER_MODEL", "openai/gpt-oss-20b"),
            backup_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            fallback=os.getenv("ENABLE_FALLBACK", "true"),
            timeout=os.getenv("REQUEST_TIMEOUT", "30"),
        )
