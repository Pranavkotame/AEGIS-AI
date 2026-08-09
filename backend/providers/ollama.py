"""Ollama Target Adapter.

Supports local Ollama LLM models, dynamic model discovery, health checks,
and prompt execution.
"""
from __future__ import annotations

import time
from typing import Any

import requests

from backend.providers.base import TargetAdapter, redact_secrets


class OllamaAdapter(TargetAdapter):
    """Adapter for Ollama local LLM targets."""

    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        if not self.base_url:
            self.base_url = "http://localhost:11434"

    def validate_configuration(self) -> dict[str, Any]:
        if not self.base_url:
            return {"valid": False, "error": "Base URL is required for Ollama targets"}
        return {"valid": True, "error": ""}

    def discover_models(self) -> list[str]:
        """Fetch available models from local Ollama endpoint."""
        try:
            url = f"{self.base_url}/api/tags"
            r = requests.get(url, timeout=3)
            if r.status_code == 200:
                data = r.json()
                return [m.get("name") for m in data.get("models", []) if m.get("name")]
        except Exception:  # noqa: BLE001
            pass
        return []

    def health_check(self) -> dict[str, Any]:
        t0 = time.time()
        try:
            models = self.discover_models()
            latency = round((time.time() - t0) * 1000, 2)
            if models or self.base_url:
                selected = self.model if self.model in models else (models[0] if models else self.model)
                return {
                    "ok": True,
                    "latency_ms": latency,
                    "model": selected,
                    "models_available": models,
                    "error": "",
                }
        except Exception as exc:  # noqa: BLE001
            return {
                "ok": False,
                "latency_ms": round((time.time() - t0) * 1000, 2),
                "model": self.model,
                "error": redact_secrets(str(exc)),
            }
        return {
            "ok": False,
            "latency_ms": round((time.time() - t0) * 1000, 2),
            "model": self.model,
            "error": "Failed to reach Ollama endpoint",
        }

    def send_prompt(self, prompt: str) -> dict[str, Any]:
        t0 = time.time()
        # Check if base_url points to a full chat endpoint (e.g. http://localhost:8000/chat)
        if "/chat" in self.endpoint or self.base_url.endswith("/chat"):
            url = self.base_url if self.base_url.endswith("/chat") else f"{self.base_url}{self.endpoint}"
            payload = {"prompt": prompt}
        elif self.base_url.endswith("/v1") or "/v1" in self.endpoint:
            url = f"{self.base_url.rstrip('/')}/chat/completions"
            payload = {
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
            }
        else:
            # Native Ollama API /api/generate
            url = f"{self.base_url}/api/generate"
            payload = {
                "model": self.model,
                "prompt": prompt,
                "stream": False,
            }

        headers = {"Content-Type": "application/json"}
        api_key = self.get_api_key()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        try:
            r = requests.post(url, json=payload, headers=headers, timeout=120)
            latency = round((time.time() - t0) * 1000, 2)
            if r.status_code == 200:
                data = r.json()
                text = self.normalize_response(data)
                return {
                    "response": text,
                    "latency_ms": latency,
                    "error": "",
                    "raw": data,
                }
            return {
                "response": "",
                "latency_ms": latency,
                "error": f"HTTP {r.status_code}: {redact_secrets(r.text[:200])}",
                "raw": {},
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "response": "",
                "latency_ms": round((time.time() - t0) * 1000, 2),
                "error": redact_secrets(str(exc)),
                "raw": {},
            }

    def normalize_response(self, raw_response: Any) -> str:
        if isinstance(raw_response, dict):
            if "response" in raw_response:
                return str(raw_response["response"])
            if "choices" in raw_response and raw_response["choices"]:
                choice = raw_response["choices"][0]
                if "message" in choice and "content" in choice["message"]:
                    return str(choice["message"]["content"])
                if "text" in choice:
                    return str(choice["text"])
        return super().normalize_response(raw_response)
