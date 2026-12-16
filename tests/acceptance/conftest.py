"""Acceptance tests on a read-only copy of the local report library (change request UC-7).

The library is the one that ``uv run reporttrace-ingest`` built on this machine. It is not
in the repository, so these tests are collected only where it exists: in ``data/live-check``,
or in the folder that ``REPORTTRACE_ACCEPTANCE_DATA`` names. Where it does not exist, pytest
collects nothing from this folder and reports nothing as skipped.

Every test is offline: the recording fake model stands for the chat model, the index uses the
local embedding model, and the tools, the stores, and the answer check are the real ones. The
database and the index are copied to a temporary folder first, and the copy of the database
is opened read-only, so the library itself is never touched.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from reporttrace.agent.models import ChromaDefaultEmbeddings
from reporttrace.storage.database import open_library
from reporttrace.storage.figures import FigureStore
from reporttrace.storage.passages import PassageStore
from reporttrace.storage.vectors import PassageIndex

SOURCE = Path(os.environ.get("REPORTTRACE_ACCEPTANCE_DATA", "data/live-check"))
DATABASE = "reporttrace.db"
INDEX = "chroma"

collect_ignore_glob = (
    [] if (SOURCE / DATABASE).is_file() and (SOURCE / INDEX).is_dir() else ["test_*.py"]
)


@dataclass
class RealLibrary:
    """The stores of the copied library, as the question service takes them."""

    connection: sqlite3.Connection
    passages: PassageStore
    figures: FigureStore
    index: PassageIndex


@pytest.fixture(scope="session")
def real_library(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RealLibrary]:
    """A copy of the local library; the copy of the database is opened read-only."""
    folder = tmp_path_factory.mktemp("real-library")
    shutil.copy2(SOURCE / DATABASE, folder / DATABASE)
    shutil.copytree(SOURCE / INDEX, folder / INDEX)
    connection = open_library(folder / DATABASE, read_only=True)
    library = RealLibrary(
        connection=connection,
        passages=PassageStore(connection),
        figures=FigureStore(connection),
        index=PassageIndex(folder / INDEX, ChromaDefaultEmbeddings()),
    )
    yield library
    connection.close()
