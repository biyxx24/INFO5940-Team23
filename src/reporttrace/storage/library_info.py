"""Facts about the library as a whole (D10)."""

from __future__ import annotations

import sqlite3

EMBEDDING_MODEL_KEY = "embedding_model"
BUILT_AT_KEY = "built_at"


class LibraryInfoStore:
    """Read the facts recorded when the library was built."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    def get(self, key: str) -> str | None:
        """Return one recorded value, or ``None``."""
        row = self._db.execute("SELECT value FROM library_info WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row else None

    def embedding_model(self) -> str | None:
        """Return the embedding model that built the index (D10)."""
        return self.get(EMBEDDING_MODEL_KEY)

    def matches_embedding_model(self, configured: str) -> bool:
        """True when the index was built with the configured model (NFR-7.4)."""
        return self.embedding_model() == configured
