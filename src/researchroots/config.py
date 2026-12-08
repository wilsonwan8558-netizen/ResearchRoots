"""All runtime configuration comes from environment variables (optionally a .env file).

Switching data source, LLM provider or hosting environment never requires code changes.
"""
import os
from pathlib import Path

ROOT = Path(os.environ.get("RESEARCHROOTS_ROOT", Path(__file__).resolve().parents[2]))
try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env", override=False)
except ImportError:  # python-dotenv is optional
    pass


def env(name, default=""):
    return os.environ.get(name, default).strip()


def settings():
    """Read fresh each call so tests and restarts pick up changes."""
    return {
        "auth_enabled": env("AUTH_ENABLED", "0").lower() in ("1", "true", "yes"),   # HTTP Basic auth for the site
        "auth_username": env("AUTH_USERNAME"),
        "auth_password": os.environ.get("AUTH_PASSWORD", ""),
        "data_provider": env("DATA_PROVIDER", "snapshot").lower(),   # snapshot | openalex
        "llm_provider": env("LLM_PROVIDER", "none").lower(),         # none | ollama | groq | gemini
        "openalex_api_key": env("OPENALEX_API_KEY"),
        "ollama_base_url": env("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        "ollama_model": env("OLLAMA_MODEL", "qwen3:1.7b"),
        "groq_api_key": env("GROQ_API_KEY"),
        "groq_model": env("GROQ_MODEL", "openai/gpt-oss-20b"),
        "gemini_api_key": env("GEMINI_API_KEY") or env("GOOGLE_API_KEY"),
        "gemini_model": env("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        "max_papers": int(env("MAX_PAPERS", "50")),
        "host": env("HOST", "127.0.0.1"),
        "port": int(env("PORT", "8000")),
        "state_dir": Path(env("STATE_DIR") or ROOT / "state"),
    }
