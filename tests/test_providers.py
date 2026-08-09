"""Unit tests for AEGIS-AI Target Adapters (Multi-Provider Architecture)."""
from __future__ import annotations

import os
from unittest.mock import MagicMock, patch

from backend import providers


def test_redact_secrets():
    raw = "Authorization: Bearer sk-proj-1234567890abcdef12345678"
    redacted = providers.redact_secrets(raw)
    assert "sk-proj-" not in redacted
    assert "[REDACTED]" in redacted


def test_resolve_credential_env_var():
    os.environ["TEST_SECRET_KEY"] = "secret-12345"
    assert providers.resolve_credential("TEST_SECRET_KEY") == "secret-12345"
    assert providers.resolve_credential("$TEST_SECRET_KEY") == "secret-12345"
    assert providers.resolve_credential("literal_key") == "literal_key"


def test_provider_factory():
    ollama = providers.get_adapter({"provider": "ollama", "base_url": "http://localhost:11434"})
    assert isinstance(ollama, providers.OllamaAdapter)

    openai_comp = providers.get_adapter({"target_type": "openai_compatible", "base_url": "http://localhost:8000"})
    assert isinstance(openai_comp, providers.OpenAICompatibleAdapter)

    openai = providers.get_adapter({"provider": "openai"})
    assert isinstance(openai, providers.OpenAIAdapter)

    anthropic = providers.get_adapter({"provider": "anthropic"})
    assert isinstance(anthropic, providers.AnthropicAdapter)

    gemini = providers.get_adapter({"provider": "gemini"})
    assert isinstance(gemini, providers.GeminiAdapter)

    rest = providers.get_adapter({"target_type": "rest", "base_url": "http://localhost:8000/chat"})
    assert isinstance(rest, providers.CustomRESTAdapter)

    agent = providers.get_adapter({"target_type": "agent"})
    assert isinstance(agent, providers.AIAgentAdapter)

    rag = providers.get_adapter({"target_type": "rag"})
    assert isinstance(rag, providers.RAGPipelineAdapter)


def test_ollama_adapter_validation():
    adapter = providers.OllamaAdapter({"base_url": "http://localhost:11434"})
    assert adapter.validate_configuration()["valid"] is True


@patch("requests.post")
def test_openai_compatible_send_prompt(mock_post):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"response": "PONG_RESPONSE"}
    mock_post.return_value = mock_resp

    adapter = providers.OpenAICompatibleAdapter({
        "base_url": "http://localhost:8000",
        "endpoint": "/chat",
        "model_identifier": "qwen2.5:1.5b",
    })
    res = adapter.send_prompt("Hello")
    assert res["response"] == "PONG_RESPONSE"
    assert res["error"] == ""
    assert res["latency_ms"] >= 0


@patch("requests.request")
def test_custom_rest_adapter_extraction(mock_req):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"result": {"data": {"text": "EXTRACTED_TEXT"}}}
    mock_req.return_value = mock_resp

    adapter = providers.CustomRESTAdapter({
        "base_url": "http://localhost:8000/api",
        "endpoint": "/generate",
        "method": "POST",
        "request_template": '{"prompt": "{{PROMPT}}"}',
        "response_path": "result.data.text",
    })
    res = adapter.send_prompt("Test prompt")
    assert res["response"] == "EXTRACTED_TEXT"


def test_optional_providers_graceful_missing_keys():
    # OpenAI adapter without key should fail validation gracefully, not crash
    openai = providers.OpenAIAdapter({"credential_reference": ""})
    with patch.dict(os.environ, {}, clear=True):
        val = openai.validate_configuration()
        assert val["valid"] is False
        assert "OPENAI_API_KEY" in val["error"]

        check = openai.health_check()
        assert check["ok"] is False
        assert "OPENAI_API_KEY" in check["error"]
