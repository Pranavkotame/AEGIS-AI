"""OpenAI-Compatible Target Adapter.

Supports APIs following OpenAI-compatible chat completion formats,
including local targets, vLLM, LM Studio, target_app (:8000/chat), etc.
"""
from __future__ import annotations

import time
from typing import Any

import requests

from backend.providers.base import TargetAdapter, redact_secrets


class OpenAICompatibleAdapter(TargetAdapter):
    """Adapter for OpenAI-compatible REST APIs."""

    def validate_configuration(self) -> dict[str, Any]:
        if not self.base_url and not self.endpoint:
            return {"valid": False, "error": "Base URL or Endpoint is required"}
        return {"valid": True, "error": ""}

    def discover_models(self) -> list[str]:
        if not self.base_url:
            return []
        try:
            url = f"{self.base_url.rstrip('/')}/v1/models"
            r = requests.get(url, timeout=3)
            if r.status_code == 200:
                data = r.json()
                return [m.get("id") for m in data.get("data", []) if m.get("id")]
        except Exception:  # noqa: BLE001
            pass
        return []

    def health_check(self) -> dict[str, Any]:
        t0 = time.time()
        # Test target with a minimal ping or health check
        target_url = self._get_target_url()
        try:
            # Try GET health endpoint if available (like target_app /health)
            health_url = self.base_url.rstrip("/") + "/health" if self.base_url else ""
            if health_url:
                try:
                    hr = requests.get(health_url, timeout=2)
                    if hr.status_code < 500:
                        return {
                            "ok": True,
                            "latency_ms": round((time.time() - t0) * 1000, 2),
                            "model": self.model,
                            "error": "",
                        }
                except Exception:  # noqa: BLE001
                    pass

            # Otherwise test POST /chat or POST /v1/chat/completions with minimal ping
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
        except Exception as exc:  # noqa: BLE001
            return {
                "ok": False,
                "latency_ms": round((time.time() - t0) * 1000, 2),
                "model": self.model,
                "error": redact_secrets(str(exc)),
            }

    def _get_target_url(self) -> str:
        base = self.base_url.rstrip("/") if self.base_url else ""
        ep = self.endpoint if self.endpoint.startswith("/") else f"/{self.endpoint}"
        if base.endswith("/chat") or base.endswith("/completions"):
            return base
        if not ep or ep == "/":
            ep = "/chat"
        return f"{base}{ep}" if base else ep

    def send_prompt(self, prompt: str) -> dict[str, Any]:
        t0 = time.time()
        url = self._get_target_url()
        headers = {"Content-Type": "application/json"}
        api_key = self.get_api_key()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        # Standard payload formats: {"prompt": ...} or {"messages": [...]}
        if url.endswith("/chat") and not url.endswith("/v1/chat/completions"):
            payload = {"prompt": prompt}
        else:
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
