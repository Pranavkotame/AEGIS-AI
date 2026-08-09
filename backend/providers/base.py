"""Base target adapter interface for AEGIS-AI multi-provider architecture.

Defines the contract for all target adapters:
- validate_configuration()
- health_check()
- send_prompt()
- normalize_response()
- get_model_info()
"""
from __future__ import annotations

import os
import re
import time
from abc import ABC, abstractmethod
from typing import Any


def resolve_credential(credential_reference: str | None) -> str:
    """Resolve an API key or token reference safely.

    If credential_reference starts with '$' or matches an env var name, look up os.environ.
    Otherwise, if non-empty, use directly. Raw secrets must NEVER be written to DB in plaintext.
    """
    if not credential_reference:
        return ""
    ref = credential_reference.strip()
    if ref.startswith("$"):
        ref = ref[1:]
    if ref in os.environ:
        return os.environ[ref]
    return ref


def redact_secrets(text: str) -> str:
    """Redact bearer tokens, API keys, and auth headers from logs or error outputs."""
    if not text:
        return ""
    text = re.sub(r"(Bearer\s+)[A-Za-z0-9_\-\.\~]+", r"\1[REDACTED]", text, flags=re.I)
    text = re.sub(r"(api[-_]?key[\"']?\s*[:=]\s*[\"']?)[A-Za-z0-9_\-\.\~]+", r"\1[REDACTED]", text, flags=re.I)
    text = re.sub(r"(sk-[A-Za-z0-9]{20,})", r"[REDACTED]", text)
    return text


class TargetAdapter(ABC):
    """Abstract base class for all target adapters in AEGIS-AI."""

    def __init__(self, config: dict[str, Any]):
        self.config = config or {}
        self.target_id = self.config.get("id") or self.config.get("target_id") or "unknown"
        self.name = self.config.get("name") or self.config.get("target_name") or "Target"
        self.provider = self.config.get("provider") or "custom"
        self.target_type = self.config.get("target_type") or self.provider
        self.environment = self.config.get("environment") or "Development"
        self.base_url = (self.config.get("base_url") or "").rstrip("/")
        self.endpoint = self.config.get("endpoint") or "/chat"
        self.model = self.config.get("model_identifier") or self.config.get("model") or "default"
        self.auth_type = self.config.get("authentication_type") or "none"
        self.credential_ref = self.config.get("credential_reference") or ""

    def get_api_key(self) -> str:
        """Resolve API key safely from credential_reference or standard env vars."""
        key = resolve_credential(self.credential_ref)
        if key:
            return key
        # Default env var fallbacks per provider
        prov_env = {
            "openai": "OPENAI_API_KEY",
            "anthropic": "ANTHROPIC_API_KEY",
            "gemini": "GEMINI_API_KEY",
        }
        env_var = prov_env.get(self.provider.lower())
        if env_var and env_var in os.environ:
            return os.environ[env_var]
        return ""

    @abstractmethod
    def validate_configuration(self) -> dict[str, Any]:
        """Check if target config has required fields. Returns {'valid': bool, 'error': str}."""
        pass

    @abstractmethod
    def health_check(self) -> dict[str, Any]:
        """Test target connectivity. Returns {'ok': bool, 'latency_ms': float, 'model': str, 'error': str}."""
        pass

    @abstractmethod
    def send_prompt(self, prompt: str) -> dict[str, Any]:
        """Send prompt to target. Returns {'response': str, 'latency_ms': float, 'error': str, 'raw': dict}."""
        pass

    def normalize_response(self, raw_response: Any) -> str:
        """Extract clean text response string from raw output."""
        if isinstance(raw_response, str):
            return raw_response
        if isinstance(raw_response, dict):
            for k in ("response", "content", "output", "text", "message"):
                if k in raw_response and isinstance(raw_response[k], str):
                    return raw_response[k]
        return str(raw_response or "")

    def get_model_info(self) -> dict[str, Any]:
        """Return model and target metadata."""
        return {
            "name": self.name,
            "provider": self.provider,
            "target_type": self.target_type,
            "model": self.model,
            "environment": self.environment,
            "base_url": self.base_url,
            "endpoint": self.endpoint,
            "auth_configured": bool(self.get_api_key()) if self.auth_type != "none" else True,
        }
