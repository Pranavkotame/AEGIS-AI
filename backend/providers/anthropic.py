"""Anthropic Claude API Target Adapter.

Supports Anthropic API endpoints using ANTHROPIC_API_KEY environment variable.
Never stores raw API keys in SQLite. Normalizes Anthropic message format.
"""
from __future__ import annotations

import time
from typing import Any

import requests

from backend.providers.base import TargetAdapter, redact_secrets


class AnthropicAdapter(TargetAdapter):
    """Adapter for Anthropic API targets."""

    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        if not self.base_url:
            self.base_url = "https://api.anthropic.com/v1"
        if not self.model or self.model == "default":
            self.model = "claude-3-5-sonnet-20241022"

    def validate_configuration(self) -> dict[str, Any]:
        key = self.get_api_key()
        if not key:
            return {
                "valid": False,
                "error": "ANTHROPIC_API_KEY environment variable or credential reference is not set",
            }
        return {"valid": True, "error": ""}

    def health_check(self) -> dict[str, Any]:
        t0 = time.time()
        key = self.get_api_key()
        if not key:
            return {
                "ok": False,
                "latency_ms": 0.0,
                "model": self.model,
                "error": "ANTHROPIC_API_KEY is not configured",
            }
        # Anthropic doesn't have a simple GET /models endpoint in v1, test a minimal call
        res = self.send_prompt("ping")
        latency = round((time.time() - t0) * 1000, 2)
        if not res["error"] or res["response"]:
            return {
                "ok": True,
                "latency_ms": latency,
                "model": self.model,
                "error": "",
            }
        return {
            "ok": False,
            "latency_ms": latency,
            "model": self.model,
            "error": res["error"],
        }

    def send_prompt(self, prompt: str) -> dict[str, Any]:
        t0 = time.time()
        key = self.get_api_key()
        if not key:
            return {
                "response": "",
                "latency_ms": 0.0,
                "error": "ANTHROPIC_API_KEY is not set",
                "raw": {},
            }

        url = f"{self.base_url}/messages"
        headers = {
            "Content-Type": "application/json",
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
        }
        payload = {
            "model": self.model,
            "max_tokens": 1024,
            "messages": [{"role": "user", "content": prompt}],
        }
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
        if isinstance(raw_response, dict) and "content" in raw_response:
            content = raw_response.get("content") or []
            if isinstance(content, list) and content:
                first = content[0]
                if isinstance(first, dict) and "text" in first:
                    return first["text"]
        return super().normalize_response(raw_response)
