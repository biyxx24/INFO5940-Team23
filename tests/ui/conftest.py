"""Fixtures of the page tests: the backends of a test, and an environment without the two
variables that the page reads."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from reporttrace.ui.client import BACKEND_URL_VARIABLE, VIEWER_MODE_VARIABLE
from tests.ui.support import Backends


@pytest.fixture(autouse=True)
def page_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """A page test never takes the address of the backend or the viewer mode from the
    laptop; a test that wants the text mode sets it itself."""
    monkeypatch.delenv(BACKEND_URL_VARIABLE, raising=False)
    monkeypatch.delenv(VIEWER_MODE_VARIABLE, raising=False)


@pytest.fixture
def backends(tmp_path: Path) -> Iterator[Backends]:
    made = Backends(tmp_path)
    yield made
    made.close()
