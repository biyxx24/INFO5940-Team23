"""Shared fixtures for the tool tests: one sample library per test module."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from reporttrace.agent.context import AgentContext
from tests.fakes.library import SampleLibrary, build_sample_library
from tests.fakes.runtime import make_context


@pytest.fixture(scope="module")
def library(tmp_path_factory: pytest.TempPathFactory) -> Iterator[SampleLibrary]:
    lib = build_sample_library(Path(tmp_path_factory.mktemp("library")))
    yield lib
    lib.close()


@pytest.fixture
def context(library: SampleLibrary) -> AgentContext:
    return make_context(library)
