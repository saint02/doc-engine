"""
Document Engine V2 - Configuration

Reads environment variables for API keys, model settings, and output paths.
Auto-loads from the backend .env file so keys don't need to be duplicated.
"""

import os
from pathlib import Path
from typing import List


def _load_backend_env():
    """
    Auto-load the AsherStaffBE/.env file so the Python engine can reuse
    the same API keys without duplicating them.
    """
    # Walk up from doc_engine/app/ to find AsherStaffBE/.env
    current = Path(__file__).resolve().parent  # app/
    project_root = current.parent.parent       # AsherStaffFE/
    backend_env = project_root / "AsherStaffBE" / ".env"

    if not backend_env.exists():
        return

    with open(backend_env, "r") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            # Only set if not already in env (explicit env vars take priority)
            if key not in os.environ and value:
                os.environ[key] = value


# Load backend .env before reading any env vars
_load_backend_env()


class Settings:
    """Configuration singleton read from environment."""

    # ── Gemini ──────────────────────────────────────────────────
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    GEMINI_API_BASE: str = "https://generativelanguage.googleapis.com/v1beta"
    GEMINI_TIMEOUT: int = int(os.getenv("GEMINI_TIMEOUT", "180"))
    GEMINI_MAX_RETRIES: int = 3
    USE_CONTEXT_CACHE: bool = os.getenv("DOC_ENGINE_USE_CONTEXT_CACHE", "false").lower() in ("true", "1", "yes")
    RESEARCH_CONTEXT_MAX_CHARS: int = int(os.getenv("DOC_ENGINE_RESEARCH_CONTEXT_MAX_CHARS", "3000"))

    # ── Generation defaults ─────────────────────────────────────
    DEFAULT_TEMPERATURE: float = 0.7
    DEFAULT_MAX_OUTPUT_TOKENS: int = int(os.getenv("DOC_ENGINE_MAX_OUTPUT_TOKENS", "4096"))
    SINGLE_CALL_MAX_SECTIONS: int = int(os.getenv("SINGLE_CALL_MAX_SECTIONS", "6"))  # Use per-section if more
    WORD_TOKEN_RATIO: float = 1.3  # 1 word ≈ 1.3 tokens
    MAX_CONTINUATION_ATTEMPTS: int = int(os.getenv("DOC_ENGINE_MAX_CONTINUATIONS", "2"))
    MAX_COMPLETION_ATTEMPTS: int = int(os.getenv("DOC_ENGINE_MAX_COMPLETIONS", "1"))
    SHORT_THRESHOLD: float = 0.70  # re-gen if < 70% of target words

    # Section token caps by content type (balanced defaults)
    SECTION_TOKEN_CAPS = {
        "PROSE": int(os.getenv("DOC_ENGINE_TOKENS_PROSE", "3072")),
        "TABLE": int(os.getenv("DOC_ENGINE_TOKENS_TABLE", "2048")),
        "LIST_BULLET": int(os.getenv("DOC_ENGINE_TOKENS_LIST", "1536")),
        "LIST_NUMBERED": int(os.getenv("DOC_ENGINE_TOKENS_LIST", "1536")),
        "APPENDIX": int(os.getenv("DOC_ENGINE_TOKENS_APPENDIX", "2048")),
        "HEADING": int(os.getenv("DOC_ENGINE_TOKENS_HEADING", "768")),
        "COVER": int(os.getenv("DOC_ENGINE_TOKENS_COVER", "768")),
        "TOC": int(os.getenv("DOC_ENGINE_TOKENS_TOC", "768")),
    }

    # ── Web Research (optional) ─────────────────────────────────
    WEB_RESEARCH_PROVIDERS: str = os.getenv("WEB_RESEARCH_PROVIDERS", "tavily,serpapi,bing,cse")
    WEB_RESEARCH_TIMEOUT: int = int(os.getenv("WEB_RESEARCH_TIMEOUT", "30"))
    # Tavily
    WEB_RESEARCH_API_URL: str = os.getenv("WEB_RESEARCH_API_URL", "https://api.tavily.com/search")
    WEB_RESEARCH_API_KEY: str = os.getenv("WEB_RESEARCH_API_KEY", "")
    # SerpAPI
    SERPAPI_KEY: str = os.getenv("SERPAPI_KEY", "")
    # Bing Web Search
    BING_SEARCH_KEY: str = os.getenv("BING_SEARCH_KEY", "")
    BING_SEARCH_URL: str = os.getenv("BING_SEARCH_URL", "https://api.bing.microsoft.com/v7.0/search")
    # Google CSE
    GOOGLE_CSE_KEY: str = os.getenv("GOOGLE_CSE_KEY", "")
    GOOGLE_CSE_CX: str = os.getenv("GOOGLE_CSE_CX", "")

    # ── Output ──────────────────────────────────────────────────
    OUTPUT_DIR: str = os.getenv("DOC_ENGINE_OUTPUT", "/tmp/doc_engine")

    def __init__(self):
        self._keys: List[str] = []
        self._load_keys()

    def _load_keys(self):
        """Collect all available Gemini API keys from env."""
        primary = os.getenv("GEMINI_API_KEY", "")
        if primary:
            self._keys.append(primary)

        # Support GEMINI_API_KEY_1 .. GEMINI_API_KEY_10
        for i in range(1, 11):
            k = os.getenv(f"GEMINI_API_KEY_{i}", "")
            if k and k not in self._keys:
                self._keys.append(k)

        # Also accept the VITE keys used by the TS side
        for name in ("VITE_GOOGLE_AI_KEY",):
            k = os.getenv(name, "")
            if k and k not in self._keys:
                self._keys.append(k)

        for i in range(1, 11):
            k = os.getenv(f"VITE_GOOGLE_AI_KEY_{i}", "")
            if k and k not in self._keys:
                self._keys.append(k)

    @property
    def gemini_keys(self) -> List[str]:
        return self._keys

    @property
    def has_keys(self) -> bool:
        return len(self._keys) > 0


settings = Settings()
