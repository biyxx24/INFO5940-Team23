"""The Chroma vector index of the passages (FR-1.5)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings
from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings

from reporttrace.domain import Filing, Passage

COLLECTION_NAME = "passages"
EMBED_BATCH_SIZE = 64


def _client(persist_directory: Path) -> Any:
    persist_directory.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(
        path=str(persist_directory),
        settings=ChromaSettings(anonymized_telemetry=False, allow_reset=False),
    )


def _store(persist_directory: Path, embeddings: Embeddings) -> Chroma:
    return Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=embeddings,
        client=_client(persist_directory),
        collection_metadata={"hnsw:space": "cosine"},
    )


def _year_filter(ticker: str, fiscal_year: int) -> dict[str, Any]:
    return {"$and": [{"ticker": ticker}, {"fiscal_year": fiscal_year}]}


def _metadata(passage: Passage) -> dict[str, str | int]:
    return {
        "ticker": passage.ticker,
        "fiscal_year": passage.fiscal_year,
        "section": passage.section,
        "evidence_id": passage.evidence_id,
        "position": passage.position,
        "filing_url": passage.filing_url,
    }


class PassageIndex:
    """Search the passages by meaning within one company and one fiscal year."""

    def __init__(self, persist_directory: Path, embeddings: Embeddings) -> None:
        self._store = _store(persist_directory, embeddings)

    def search(self, query: str, ticker: str, fiscal_year: int, top_k: int) -> list[Passage]:
        """Search the passages collection by meaning, filtered on ticker and fiscal_year."""
        documents = self._store.similarity_search(
            query, k=top_k, filter=_year_filter(ticker, fiscal_year)
        )
        passages = []
        for document in documents:
            meta = document.metadata
            passages.append(
                Passage(
                    evidence_id=str(meta["evidence_id"]),
                    ticker=str(meta["ticker"]),
                    fiscal_year=int(meta["fiscal_year"]),
                    section=str(meta["section"]),
                    position=int(meta["position"]),
                    text=document.page_content,
                    filing_url=str(meta["filing_url"]),
                )
            )
        return passages

    def count(self) -> int:
        """Return the number of stored vectors."""
        return len(self._store.get(include=[])["ids"])


class IndexWriter:
    """Write passages into the index; used by the ingestion script only."""

    def __init__(self, persist_directory: Path, embeddings: Embeddings) -> None:
        self._persist_directory = persist_directory
        self._embeddings = embeddings
        self._store = _store(persist_directory, embeddings)

    def reset(self) -> None:
        """Remove every vector, for example when the embedding model changed (D10)."""
        self._store.delete_collection()
        self._store = _store(self._persist_directory, self._embeddings)

    def retain_years(self, ticker: str, fiscal_years: list[int]) -> int:
        """Delete the vectors of the company's fiscal years that are not listed; return how many."""
        stored = self._store.get(where={"ticker": ticker}, include=["metadatas"])
        old = [
            vector_id
            for vector_id, meta in zip(stored["ids"], stored["metadatas"] or [], strict=False)
            if int(meta["fiscal_year"]) not in fiscal_years
        ]
        if old:
            self._store.delete(ids=old)
        return len(old)

    def replace_filing(self, filing: Filing, passages: list[Passage]) -> int:
        """Embed each passage once and store it with its metadata (FR-1.5, NFR-2.1).

        Returns the number of passages embedded: 0 when the stored passages of the filing
        already have the same IDs and texts.
        """
        stored = self._store.get(
            where=_year_filter(filing.ticker, filing.fiscal_year), include=["documents"]
        )
        stored_texts = dict(zip(stored["ids"], stored["documents"] or [], strict=False))
        new_texts = {p.evidence_id: p.text for p in passages}
        if stored_texts == new_texts:
            return 0
        if stored["ids"]:
            self._store.delete(ids=list(stored["ids"]))
        for start in range(0, len(passages), EMBED_BATCH_SIZE):
            batch = passages[start : start + EMBED_BATCH_SIZE]
            self._store.add_texts(
                texts=[p.text for p in batch],
                metadatas=[_metadata(p) for p in batch],
                ids=[p.evidence_id for p in batch],
            )
        return len(passages)
