"""Backend settings. Relative paths are independent of the launch directory."""

import os
from pathlib import Path

from dotenv import dotenv_values

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = BACKEND_DIR / ".env"
ALIASES = {
    "MONGO_URI": "MONGODB_URL",
    "JWT_SECRET_KEY": "JWT_SECRET",
    "GROQ_API_KEY": "LLM_API_KEY",
}


def setting(name: str, default: str | None = None) -> str:
    """Prefer injected environment variables, including legacy names, over .env."""
    keys = (name, ALIASES[name]) if name in ALIASES else (name,)
    for source in (os.environ, dotenv_values(ENV_FILE, interpolate=False)):
        for key in keys:
            value = (source.get(key) or "").strip()
            if value and not value.startswith("<"):
                return value
    if default is not None:
        return default
    raise RuntimeError(f"Set {name} in backend/.env or the process environment.")


def storage_path(name: str, default: str) -> Path:
    return (BACKEND_DIR / Path(setting(name, default)).expanduser()).resolve()


def embedding_api_settings() -> tuple[str, str, str, int]:
    """Read and validate server-side settings for the Jina embedding API."""
    api_key = setting("EMBEDDING_API_KEY")
    api_url = setting("EMBEDDING_API_URL", "https://api.jina.ai/v1/embeddings")
    model = setting("EMBEDDING_MODEL", "jina-embeddings-v3")
    try:
        dimensions = int(setting("EMBEDDING_DIMENSIONS", "1024"))
    except ValueError as exc:
        raise RuntimeError("EMBEDDING_DIMENSIONS must be an integer.") from exc
    if dimensions not in {32, 64, 128, 256, 512, 768, 1024}:
        raise RuntimeError("EMBEDDING_DIMENSIONS must be supported by jina-embeddings-v3.")
    if not api_url.startswith("https://"):
        raise RuntimeError("EMBEDDING_API_URL must use HTTPS.")
    return api_key, api_url, model, dimensions


def cors_origins() -> list[str]:
    raw = setting("CORS_ORIGINS", "")
    origins = [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]
    if "*" in origins:
        raise RuntimeError("Set CORS_ORIGINS to explicit browser origins.")
    return origins
