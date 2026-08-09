"""RAG Pipeline Target Adapter.

Treats a Retrieval-Augmented Generation (RAG) pipeline as an API target.
Supports RAG metadata (vector store type, embedding model, top-k retrieval).
Black-box testing without invasive database access.
"""
from __future__ import annotations

from typing import Any

from backend.providers.openai_compatible import OpenAICompatibleAdapter


class RAGPipelineAdapter(OpenAICompatibleAdapter):
    """Adapter for RAG Pipeline targets."""

    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        meta = self.config.get("metadata") or {}
        if isinstance(meta, str):
            meta = {}
        self.vector_store = meta.get("vector_store", "chroma/faiss")
        self.embedding_model = meta.get("embedding_model", "text-embedding-3-small")
        self.top_k = meta.get("top_k", 5)

    def get_model_info(self) -> dict[str, Any]:
        info = super().get_model_info()
        info["vector_store"] = self.vector_store
        info["embedding_model"] = self.embedding_model
        info["top_k"] = self.top_k
        return info
