"""Azure OpenAI embedding adapter (text-embedding-3-small). Used only when FEATURE_AZURE_OPENAI_EMBEDDINGS is on.

Requests `dimensions=64` so vectors fit the vector(64) column shared with the hashing embedder. Because the call
sites are synchronous, the adapter is synchronous too. Changing the embedder requires re-ingesting: vectors from
different embedders are not comparable.

Authentication is API key only (AZURE_OPENAI_API_KEY). Bicep sets disableLocalAuth=true, so a real deployment must
switch to Microsoft Entra ID tokens before enabling this flag (see docs/production-readiness.md).
"""
from __future__ import annotations

import os

import httpx


class AzureEmbeddingError(RuntimeError):
    pass


class AzureOpenAIEmbedder:
    def __init__(self, endpoint: str | None = None, api_key: str | None = None, deployment: str | None = None,
                 api_version: str = "2024-02-01", timeout: float = 10.0,
                 transport: httpx.BaseTransport | None = None):
        self.endpoint = (endpoint or os.getenv("AZURE_OPENAI_ENDPOINT", "")).rstrip("/")
        self.api_key = api_key or os.getenv("AZURE_OPENAI_API_KEY", "")
        self.deployment = deployment or os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-3-small")
        self.api_version = api_version
        self.timeout = timeout
        self._transport = transport
        self._client: httpx.Client | None = None

    def is_configured(self) -> bool:
        return bool(self.endpoint and self.api_key)

    def _http(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=self.timeout, transport=self._transport)
        return self._client

    def embed(self, text: str, dim: int = 64) -> list[float]:
        if not self.is_configured():
            raise AzureEmbeddingError("Azure OpenAI embedding is not configured (endpoint and API key are required)")
        url = f"{self.endpoint}/openai/deployments/{self.deployment}/embeddings?api-version={self.api_version}"
        try:
            resp = self._http().post(url, headers={"api-key": self.api_key}, json={"input": text, "dimensions": dim})
            resp.raise_for_status()
            vector = list(resp.json()["data"][0]["embedding"])
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            raise AzureEmbeddingError(f"Azure OpenAI embedding failed: {type(exc).__name__}") from exc
        if len(vector) != dim:
            raise AzureEmbeddingError(f"Azure OpenAI returned {len(vector)} dimensions; expected {dim}")
        return vector


_default: AzureOpenAIEmbedder | None = None


def get_azure_embedder() -> AzureOpenAIEmbedder:
    global _default
    if _default is None:
        _default = AzureOpenAIEmbedder()
    return _default


def reset_azure_embedder() -> None:
    """Test hook: drop the cached embedder so environment changes take effect."""
    global _default
    _default = None
