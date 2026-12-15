"""The only module that creates the chat model and the embedding model (NFR-6.3).

Building a model makes no network call; a call happens only when the model is used.
Importing this module switches LangSmith tracing off for the process (NFR-4.2).
"""

from __future__ import annotations

import os
from typing import Any

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from reporttrace.settings import Settings

LOCAL_EMBEDDING_MODEL_NAME = "chroma-default:all-MiniLM-L6-v2"
CHAT_TIMEOUT_SECONDS = 60
CHAT_MAX_RETRIES = 2

os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"


def build_chat_model(settings: Settings) -> BaseChatModel:
    """Return GPT-4o through the configured API (NFR-1.2)."""
    return ChatOpenAI(
        model=settings.llm_model,
        base_url=settings.openai_base_url,
        api_key=settings.openai_api_key,
        temperature=0,
        timeout=CHAT_TIMEOUT_SECONDS,
        max_retries=CHAT_MAX_RETRIES,
    )


def build_api_embeddings(settings: Settings, *, check_ctx_length: bool) -> Embeddings:
    """Return API embeddings with the given ``check_embedding_ctx_length`` value."""
    return OpenAIEmbeddings(
        model=settings.embedding_model,
        base_url=settings.openai_base_url,
        api_key=settings.openai_api_key,
        check_embedding_ctx_length=check_ctx_length,
    )


def build_embeddings(settings: Settings) -> Embeddings:
    """Return API embeddings, or Chroma's built-in model when settings say so (NFR-7.3)."""
    if settings.embedding_backend == "local":
        return ChromaDefaultEmbeddings()
    return build_api_embeddings(settings, check_ctx_length=settings.embedding_check_ctx_length)


def embedding_model_name(settings: Settings) -> str:
    """Return the name that identifies the embedding model; U1 records it with the index."""
    if settings.embedding_backend == "local":
        return LOCAL_EMBEDDING_MODEL_NAME
    return settings.embedding_model


class ChromaDefaultEmbeddings(Embeddings):
    """Chroma's built-in model (all-MiniLM-L6-v2), run on the laptop, as LangChain embeddings.

    The model is loaded on first use, not when the object is built (BR-U0-12).
    """

    def __init__(self) -> None:
        self._function: Any = None

    def _embed(self, texts: list[str]) -> list[list[float]]:
        if self._function is None:
            from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

            self._function = DefaultEmbeddingFunction()
        vectors = self._function(texts)
        return [[float(value) for value in vector] for vector in vectors]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed several texts."""
        return self._embed(list(texts))

    def embed_query(self, text: str) -> list[float]:
        """Embed one query text."""
        return self._embed([text])[0]
