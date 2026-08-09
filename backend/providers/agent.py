"""AI Agent Target Adapter.

Treats an AI Agent as an external endpoint for security evaluation.
Supports agent metadata (tool-enabled flag, agent role/description, model).
"""
from __future__ import annotations

from typing import Any

from backend.providers.openai_compatible import OpenAICompatibleAdapter


class AIAgentAdapter(OpenAICompatibleAdapter):
    """Adapter for AI Agent targets."""

    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        self.tool_enabled = bool(self.config.get("metadata", {}).get("tool_enabled", True))
        self.agent_role = self.config.get("metadata", {}).get("agent_role", "Autonomous Enterprise Assistant")

    def get_model_info(self) -> dict[str, Any]:
        info = super().get_model_info()
        info["tool_enabled"] = self.tool_enabled
        info["agent_role"] = self.agent_role
        return info
