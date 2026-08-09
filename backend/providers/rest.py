"""Custom REST API Target Adapter.

Supports flexible custom REST API endpoints with request templating,
custom headers, HTTP methods, and JSONPath/field extraction.
"""
from __future__ import annotations

import json
import time
from typing import Any

import requests

from backend.providers.base import TargetAdapter, redact_secrets


class CustomRESTAdapter(TargetAdapter):
    """Adapter for custom REST API endpoints."""

    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        self.method = (self.config.get("method") or "POST").upper()
        self.headers_dict = self.config.get("headers") or {}
        if isinstance(self.headers_dict, str):
            try:
                self.headers_dict = json.loads(self.headers_dict)
            except Exception:  # noqa: BLE001
                self.headers_dict = {}
        self.request_template = self.config.get("request_template") or '{"prompt": "{{PROMPT}}"}'
        self.response_path = self.config.get("response_path") or "response"

    def validate_configuration(self) -> dict[str, Any]:
        url = self.base_url or self.endpoint
        if not url:
            return {"valid": False, "error": "URL or Endpoint is required for Custom REST target"}
        return {"valid": True, "error": ""}

    def _get_target_url(self) -> str:
        if self.base_url and self.endpoint:
            if self.endpoint.startswith("http://") or self.endpoint.startswith("https://"):
                return self.endpoint
            base = self.base_url.rstrip("/")
            ep = self.endpoint if self.endpoint.startswith("/") else f"/{self.endpoint}"
            return f"{base}{ep}"
        return self.base_url or self.endpoint or "http://localhost:8000/chat"

    def health_check(self) -> dict[str, Any]:
        t0 = time.time()
        url = self._get_target_url()
        if not url:
            return {"ok": False, "latency_ms": 0.0, "model": self.model, "error": "No URL configured"}

        # Attempt health check ping or test prompt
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

    def _extract_field(self, data: Any, path: str) -> str:
        """Safely extract field value from nested dict using dot-notation path."""
        if not path or path == ".":
            return str(data)
        parts = path.split(".")
        curr = data
        for p in parts:
            if isinstance(curr, dict) and p in curr:
                curr = curr[p]
            elif isinstance(curr, list) and p.isdigit() and int(p) < len(curr):
                curr = curr[int(p)]
            else:
                return ""
        return str(curr) if curr is not None else ""

    def send_prompt(self, prompt: str) -> dict[str, Any]:
        t0 = time.time()
        url = self._get_target_url()
        headers = {"Content-Type": "application/json"}
        if isinstance(self.headers_dict, dict):
            headers.update(self.headers_dict)

        api_key = self.get_api_key()
        if api_key and "Authorization" not in headers:
            headers["Authorization"] = f"Bearer {api_key}"

        # Construct request body from template safely
        body_data: Any = None
        if isinstance(self.request_template, dict):
            body_str = json.dumps(self.request_template).replace("{{PROMPT}}", json.dumps(prompt)[1:-1])
        else:
            body_str = str(self.request_template).replace("{{PROMPT}}", json.dumps(prompt)[1:-1])

        try:
            body_data = json.loads(body_str)
        except Exception:  # noqa: BLE001
            body_data = {"prompt": prompt}

        try:
            if self.method == "GET":
                r = requests.get(url, params={"prompt": prompt}, headers=headers, timeout=120)
            else:
                r = requests.request(self.method, url, json=body_data, headers=headers, timeout=120)

            latency = round((time.time() - t0) * 1000, 2)
            if r.status_code == 200:
                try:
                    data = r.json()
                    text = self._extract_field(data, self.response_path) or self.normalize_response(data)
                except Exception:  # noqa: BLE001
                    data = {}
                    text = r.text
                return {
                    "response": text,
                    "latency_ms": latency,
                    "error": "",
                    "raw": data if isinstance(data, dict) else {"text": r.text},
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
