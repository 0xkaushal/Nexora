"""
tests/test_llm.py
-----------------
Unit tests for the LLM factory.
No real API calls — validates config logic only.
"""

import os
import pytest
from unittest.mock import patch


def test_openrouter_raises_without_api_key():
    from nexora.agent.llm import build_llm

    env = {k: v for k, v in os.environ.items() if k != "OPENROUTER_API_KEY"}
    with patch.dict(os.environ, env, clear=True):
        with pytest.raises(EnvironmentError, match="OPENROUTER_API_KEY"):
            build_llm(provider="openrouter")


def test_openai_raises_without_api_key():
    from nexora.agent.llm import build_llm

    env = {k: v for k, v in os.environ.items() if k != "OPENAI_API_KEY"}
    with patch.dict(os.environ, env, clear=True):
        with pytest.raises(EnvironmentError, match="OPENAI_API_KEY"):
            build_llm(provider="openai")


def test_unknown_provider_raises():
    from nexora.agent.llm import build_llm

    with pytest.raises(ValueError, match="Unknown provider"):
        build_llm(provider="anthropic_direct")


def test_openrouter_builds_with_key():
    from nexora.agent.llm import build_llm

    with patch.dict(os.environ, {"OPENROUTER_API_KEY": "sk-test-123"}):
        llm = build_llm(provider="openrouter", model="openai/gpt-4o-mini")
        assert llm.model_name == "openai/gpt-4o-mini"
        assert llm.openai_api_base == "https://openrouter.ai/api/v1"


def test_openai_builds_with_key():
    from nexora.agent.llm import build_llm

    with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test-456"}):
        llm = build_llm(provider="openai", model="gpt-4o-mini")
        assert llm.model_name == "gpt-4o-mini"
