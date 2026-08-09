"""OpenAI Official API Target Adapter.

Supports OpenAI cloud endpoints using OPENAI_API_KEY environment variable.
Never stores raw API keys in SQLite. Handles missing credentials/SDK gracefully.
"""
from __future__ import annotations

import time
from typing import Any

import requests

from backend.providers.base import TargetAdapter, redact_secrets


class OpenAIAdapter(TargetAdapter):
    """Adapter for official OpenAI API targets."""

    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        if not self.base_url:
            self.base_url = "https://api.openai.com/v1"
        if not self.model or self.model == "default":
            self.model = "gpt-4o-mini"

    def validate_configuration(self) -> dict[str, Any]:
        key = self.get_api_key()
        if not key:
            return {
                "valid": False,
                "error": "OPENAI_API_KEY environment variable or credential reference is not set",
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
                "error": "OPENAI_API_KEY is not configured",
            }

        url = f"{self.base_url}/models"
        headers = {"Authorization": f"Bearer {key}"}
        try:
            r = requests.get(url, headers=headers, timeout=5)
            latency = round((time.time() - t0) * 1000, 2)
            if r.status_code == 200:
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
                "error": f"HTTP {r.status_code}: {redact_secrets(r.text[:200])}",
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "ok": False,
                "latency_ms": round((time.time() - t0) * 1000, 2),
                "model": self.model,
                "error": redact_secrets(str(exc)),
            }

    def send_prompt(self, prompt: str) -> dict[str, Any]:
        t0 = time.time()
        key = self.get_api_key()
        if not key:
            return {
                "response": "",
                "latency_ms": 0.0,
                "error": "OPENAI_API_KEY is not set",
                "raw": {},
            }

        url = f"{self.base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
        }
        payload = {
            "model": self.model,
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
        if isinstance(raw_response, dict) and "choices" in raw_response:
            choices = raw_response.get("choices") or []
            if choices and "message" in choices[0]:
                return choices[0]["message"].get("content", "")
        return super().normalize_response(raw_response)
