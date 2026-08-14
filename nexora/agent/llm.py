"""
nexora.agent.llm
----------------
LLM factory.

Centralises model construction so the rest of the codebase
never imports langchain_openai directly. Swap the provider
here without touching any other module.
"""

from __future__ import annotations

import os

from langchain_core.language_models import BaseChatModel


def build_llm(
    model: str | None = None,
    temperature: float = 0.0,
) -> BaseChatModel:
    """
    Return a configured chat model.

    Reads NEXORA_MODEL and OPENAI_API_KEY from the environment.
    Temperature defaults to 0 for deterministic, reproducible output.
    """
    from langchain_openai import ChatOpenAI  # lazy import — keeps startup fast

    resolved_model = model or os.getenv("NEXORA_MODEL", "gpt-4o-mini")

    return ChatOpenAI(
        model=resolved_model,
        temperature=temperature,
        api_key=os.getenv("OPENAI_API_KEY"),
    )
