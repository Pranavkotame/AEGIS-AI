"""Google Gemini API Target Adapter.

Supports Google Gemini REST / API endpoints using GEMINI_API_KEY environment variable.
Never stores raw API keys in SQLite. Handles missing credentials/SDK gracefully.
"""
from __future__ import annotations

import time
from typing import Any

import requests

from backend.providers.base import TargetAdapter, redact_secrets


class GeminiAdapter(TargetAdapter):
    """Adapter for Google Gemini API targets."""

    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        if not self.base_url:
            self.base_url = "https://generativelanguage.googleapis.com/v1beta"
        if not self.model or self.model == "default":
            self.model = "gemini-1.5-flash"

    def validate_configuration(self) -> dict[str, Any]:
        key = self.get_api_key()
        if not key:
            return {
                "valid": False,
                "error": "GEMINI_API_KEY environment variable or credential reference is not set",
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
                "error": "GEMINI_API_KEY is not configured",
            }
        url = f"{self.base_url}/models/{self.model}?key={key}"
        try:
            r = requests.get(url, timeout=5)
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
                "error": "GEMINI_API_KEY is not set",
                "raw": {},
            }

        url = f"{self.base_url}/models/{self.model}:generateContent?key={key}"
        headers = {"Content-Type": "application/json"}
        payload = {
            "contents": [{"parts": [{"text": prompt}]}]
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
        if isinstance(raw_response, dict) and "candidates" in raw_response:
            candidates = raw_response.get("candidates") or []
            if candidates:
                content = candidates[0].get("content") or {}
                parts = content.get("parts") or []
                if parts and "text" in parts[0]:
                    return parts[0]["text"]
        return super().normalize_response(raw_response)
