"""Deterministic fake embeddings (BR-U0-26)."""

from __future__ import annotations

from langchain_core.embeddings import DeterministicFakeEmbedding


def make_fake_embeddings(size: int = 32) -> DeterministicFakeEmbedding:
    """Return embeddings that give the same vector for the same text, without any network."""
    return DeterministicFakeEmbedding(size=size)
