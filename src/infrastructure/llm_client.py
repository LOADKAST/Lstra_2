from openai import OpenAI, OpenAIError
import os
from pathlib import Path
from typing import Optional

DEFAULT_LOCAL_LLM_BASE_URL = "http://127.0.0.1:8080/v1"


def _load_local_env_file(env_path: Optional[Path] = None) -> None:
    """Load KEY=VALUE pairs from .env without overriding existing environment variables."""
    path = env_path or Path(__file__).resolve().with_name(".env")
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key or key in os.environ:
            continue
        os.environ[key] = value.strip().strip('"').strip("'")


def normalize_local_llm_base_url(raw_url: str) -> str:
    """Normalize local OpenAI-compatible endpoint and guarantee /v1 suffix."""
    base_url = (raw_url or "").strip()
    if not base_url:
        base_url = DEFAULT_LOCAL_LLM_BASE_URL

    base_url = base_url.rstrip("/")
    if not base_url.endswith("/v1"):
        base_url = f"{base_url}/v1"
    return base_url


def get_local_llm_base_url() -> str:
    _load_local_env_file()
    raw = os.getenv("LOCAL_LLM_BASE_URL", DEFAULT_LOCAL_LLM_BASE_URL)
    return normalize_local_llm_base_url(raw)


def get_local_llm_host_url() -> str:
    base_url = get_local_llm_base_url()
    if base_url.endswith("/v1"):
        return base_url[:-3]
    return base_url


OPENAI_TIMEOUT_SECONDS = 180.0
OPENAI_MAX_RETRIES = 0
LOCAL_LLM_BASE_URL = get_local_llm_base_url()

# Global infrastructure client
client = OpenAI(
    base_url=LOCAL_LLM_BASE_URL,
    api_key="sk-local-token",
    timeout=OPENAI_TIMEOUT_SECONDS,
    max_retries=OPENAI_MAX_RETRIES,
)

__all__ = [
    "client",
    "OpenAI",
    "OpenAIError",
    "OPENAI_TIMEOUT_SECONDS",
    "LOCAL_LLM_BASE_URL",
    "get_local_llm_base_url",
    "get_local_llm_host_url"
]
