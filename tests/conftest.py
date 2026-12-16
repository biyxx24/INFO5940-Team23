"""Shared fixtures. Tests never read the real .env file and never use the network."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from reporttrace.settings import Settings

TEST_KEY = "sk-test-not-a-real-key-123456"


def make_settings(tmp_path: Path, **overrides: object) -> Settings:
    """Return settings for tests, without reading the environment or .env."""
    values: dict[str, object] = {
        "openai_api_key": TEST_KEY,
        "openai_base_url": "https://api.example.test",
        "sec_user_agent": "ReportTrace tests test@example.test",
        "data_dir": tmp_path / "data",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path)


def _chroma_systems() -> dict[str, Any]:
    """The Chroma systems that this process holds open, by their identifier."""
    if "chromadb" not in sys.modules:
        return {}
    from chromadb.api.shared_system_client import SharedSystemClient

    return dict(SharedSystemClient._identifier_to_system)


@pytest.fixture(autouse=True, scope="module")
def _release_chroma_files(request: pytest.FixtureRequest) -> Iterator[None]:
    """Stop the Chroma systems that a test module opened, so that their files are closed.

    Chroma keeps one system, with its files open, for every index folder that a process
    opens. A run of the whole suite opens hundreds of temporary libraries and reached the
    limit of open files on Windows. The acceptance folder shares one library for the whole
    session and is left alone.
    """
    before = set(_chroma_systems())
    yield
    if "acceptance" in request.path.parts:
        return
    from chromadb.api.shared_system_client import SharedSystemClient

    for identifier, system in _chroma_systems().items():
        if identifier in before:
            continue
        system.stop()
        SharedSystemClient._identifier_to_system.pop(identifier, None)
        SharedSystemClient._identifier_to_refcount.pop(identifier, None)
