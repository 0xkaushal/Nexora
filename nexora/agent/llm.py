"""
nexora.agent.llm
----------------
LLM factory.

Supports two providers, selected via the NEXORA_PROVIDER env var:

    openai       — OpenAI directly (default)
    openrouter   — OpenRouter (https://openrouter.ai)

OpenRouter is OpenAI API-compatible, so we use ChatOpenAI with a
custom base_url and the required HTTP-Referer / X-Title headers.

Environment variables
---------------------
NEXORA_PROVIDER       : "openai" | "openrouter"  (default: "openai")
NEXORA_MODEL          : model string              (default depends on provider)
OPENAI_API_KEY        : required when provider=openai
OPENROUTER_API_KEY    : required when provider=openrouter
NEXORA_SITE_URL       : sent as HTTP-Referer to OpenRouter  (optional)
NEXORA_SITE_NAME      : sent as X-Title to OpenRouter       (optional)
"""

from __future__ import annotations

import os

from langchain_core.language_models import BaseChatModel

# Default models per provider
_DEFAULTS: dict[str, str] = {
    "openai": "gpt-4o-mini",
    "openrouter": "openai/gpt-4o-mini",
}

_OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


def build_llm(
    model: str | None = None,
    temperature: float = 0.0,
    provider: str | None = None,
) -> BaseChatModel:
    """
    Return a configured chat model.

    provider overrides NEXORA_PROVIDER env var.
    model overrides NEXORA_MODEL env var.
    Temperature defaults to 0 for deterministic, reproducible output.
    """
    from langchain_openai import ChatOpenAI  # lazy import — keeps startup fast

    resolved_provider = (provider or os.getenv("NEXORA_PROVIDER", "openai")).lower()

    if resolved_provider not in _DEFAULTS:
        raise ValueError(
            f"Unknown provider '{resolved_provider}'. "
            f"Valid options: {list(_DEFAULTS)}"
        )

    resolved_model = model or os.getenv("NEXORA_MODEL", _DEFAULTS[resolved_provider])

    if resolved_provider == "openrouter":
        api_key = os.getenv("OPENROUTER_API_KEY")
        if not api_key:
            raise EnvironmentError(
                "OPENROUTER_API_KEY is not set. "
                "Get your key at https://openrouter.ai/keys"
            )

        site_url = os.getenv("NEXORA_SITE_URL", "https://github.com/nexora")
        site_name = os.getenv("NEXORA_SITE_NAME", "Nexora")

        return ChatOpenAI(
            model=resolved_model,
            temperature=temperature,
            api_key=api_key,
            base_url=_OPENROUTER_BASE_URL,
            default_headers={
                "HTTP-Referer": site_url,
                "X-Title": site_name,
            },
        )

    # --- OpenAI ---
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise EnvironmentError("OPENAI_API_KEY is not set.")

    return ChatOpenAI(
        model=resolved_model,
        temperature=temperature,
        api_key=api_key,
    )
