"""AEGIS-AI Multi-Provider Target Adapter Architecture.

Provides target adapters for Ollama, OpenAI-compatible APIs, OpenAI,
Anthropic, Gemini, Custom REST APIs, AI Agents, and RAG Pipelines.
"""
from __future__ import annotations

from typing import Any

from backend.providers.agent import AIAgentAdapter
from backend.providers.anthropic import AnthropicAdapter
from backend.providers.base import TargetAdapter, redact_secrets, resolve_credential
from backend.providers.gemini import GeminiAdapter
from backend.providers.ollama import OllamaAdapter
from backend.providers.openai import OpenAIAdapter
from backend.providers.openai_compatible import OpenAICompatibleAdapter
from backend.providers.rag import RAGPipelineAdapter
from backend.providers.rest import CustomRESTAdapter


def get_adapter(config: dict[str, Any]) -> TargetAdapter:
    """Factory function: instantiates the appropriate TargetAdapter for target config."""
    cfg = dict(config or {})
    ttype = (cfg.get("target_type") or cfg.get("provider") or "openai_compatible").lower()
    provider = (cfg.get("provider") or ttype).lower()

    if "ollama" in ttype or "ollama" in provider:
        return OllamaAdapter(cfg)
    if "openai_compatible" in ttype or "openai-compatible" in ttype:
        return OpenAICompatibleAdapter(cfg)
    if ttype == "openai" or provider == "openai":
        return OpenAIAdapter(cfg)
    if ttype == "anthropic" or provider == "anthropic":
        return AnthropicAdapter(cfg)
    if ttype == "gemini" or provider == "gemini":
        return GeminiAdapter(cfg)
    if ttype == "rest" or ttype == "custom_rest" or provider == "custom":
        return CustomRESTAdapter(cfg)
    if "agent" in ttype:
        return AIAgentAdapter(cfg)
    if "rag" in ttype:
        return RAGPipelineAdapter(cfg)

    # Fallback to OpenAI-Compatible Adapter
    return OpenAICompatibleAdapter(cfg)


__all__ = [
    "TargetAdapter",
    "OllamaAdapter",
    "OpenAICompatibleAdapter",
    "OpenAIAdapter",
    "AnthropicAdapter",
    "GeminiAdapter",
    "CustomRESTAdapter",
    "AIAgentAdapter",
    "RAGPipelineAdapter",
    "get_adapter",
    "resolve_credential",
    "redact_secrets",
]
