"""Test support for U4: a runtime, an app, and a client on a test library.

Two kinds of library are used. The sample library is built by the real ingestion and is
opened by the real ``build_runtime``, with the scripted model and the fake embeddings. A
written library holds exactly the companies, reports, passages, and figures that a test
names; its runtime is put together by hand around the real question service.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from starlette.testclient import TestClient

from reporttrace.api.app import create_app
from reporttrace.domain import Company, Figure, Filing, Passage
from reporttrace.ingestion.figures import load_line_item_map
from reporttrace.runtime import Runtime, RuntimeProblem, build_runtime
from reporttrace.settings import Settings
from reporttrace.storage.companies import CompanyStore
from reporttrace.storage.database import open_library
from reporttrace.storage.figures import FigureStore
from reporttrace.storage.library_info import LibraryInfoStore
from reporttrace.storage.passages import PassageStore
from reporttrace.storage.writers import LibraryWriter
from tests.conftest import make_settings
from tests.fakes.embeddings import make_fake_embeddings
from tests.fakes.fake_index import FakePassageIndex
from tests.fakes.library import SampleLibrary, build_sample_library
from tests.fakes.question_service import make_service
from tests.fakes.recording_model import RecordingModel, recording_model

BUILT_AT = "2026-01-02T03:04:05+00:00"
_LINE_ITEMS = list(load_line_item_map().items)


@dataclass(frozen=True)
class ReportSpec:
    """One report to write: its company, its year, and its sections with their passages.

    A section is ``(label, title, texts)``; each text becomes one passage.
    """

    ticker: str
    name: str
    fiscal_year: int
    sections: tuple[tuple[str, str, tuple[str, ...]], ...] = ()
    label: str | None = None
    period_end: date | None = None
    filing_url: str | None = None


def evidence_id(ticker: str, fiscal_year: int, section: str, position: int) -> str:
    """The evidence ID of a written passage, in the form of the library."""
    code = "".join(character for character in section.upper() if character.isalnum())[:8]
    return f"{ticker}-FY{fiscal_year}-{code.ljust(4, 'X')}-{position:04d}"


@dataclass
class WrittenLibrary:
    """A library written for one test, opened read-only, with its stores."""

    settings: Settings
    connection: sqlite3.Connection
    companies: CompanyStore
    passages: PassageStore
    figures: FigureStore
    info: LibraryInfoStore
    all_passages: list[Passage]
    index: FakePassageIndex = field(default_factory=FakePassageIndex)

    def close(self) -> None:
        self.connection.close()

    def id_of(self, ticker: str, fiscal_year: int, section: str, position: int = 0) -> str:
        return evidence_id(ticker, fiscal_year, section, position)


def write_library(
    tmp_path: Path,
    reports: Sequence[ReportSpec],
    figures: Sequence[Figure] = (),
    *,
    embedding_model: str | None = None,
) -> WrittenLibrary:
    """Write a library with the given reports at the place the settings name, and open it
    read-only, as the backend does."""
    settings = make_settings(tmp_path)
    connection = open_library(settings.library_path, read_only=False)
    writer = LibraryWriter(connection)
    writer.create_schema()
    written: list[Passage] = []
    names = {spec.ticker: spec.name for spec in reports}
    numbers = {ticker: number for number, ticker in enumerate(sorted(names), start=1)}
    for ticker, name in names.items():
        writer.upsert_company(Company(ticker, name, f"{numbers[ticker]:010d}"))
    for spec in reports:
        url = spec.filing_url or f"https://www.sec.gov/Archives/{spec.ticker}/{spec.fiscal_year}"
        filing = Filing(
            accession_number=f"{numbers[spec.ticker]:010d}-{spec.fiscal_year % 100:02d}-000001",
            ticker=spec.ticker,
            fiscal_year=spec.fiscal_year,
            period_end=spec.period_end or date(spec.fiscal_year, 12, 31),
            filed_on=date(spec.fiscal_year + 1, 2, 1),
            filing_url=url,
        )
        writer.upsert_filing(filing, spec.label or f"FY{spec.fiscal_year}")
        writer.replace_sections(filing, [(label, title) for label, title, _ in spec.sections])
        own = [
            Passage(
                evidence_id=evidence_id(spec.ticker, spec.fiscal_year, label, position),
                ticker=spec.ticker,
                fiscal_year=spec.fiscal_year,
                section=label,
                position=position,
                text=text,
                filing_url=url,
            )
            for label, _title, texts in spec.sections
            for position, text in enumerate(texts)
        ]
        writer.replace_passages(filing, own)
        written.extend(own)
    for ticker in names:
        writer.replace_figures(ticker, [item for item in figures if item.ticker == ticker])
    writer.replace_line_items((item.key, item.code, item.label, item.unit) for item in _LINE_ITEMS)
    writer.set_embedding_model(embedding_model or settings.embedding_model)
    writer.set_info("built_at", BUILT_AT)
    writer.commit()
    connection.close()
    connection = open_library(settings.library_path, read_only=True)
    return WrittenLibrary(
        settings=settings,
        connection=connection,
        companies=CompanyStore(connection),
        passages=PassageStore(connection),
        figures=FigureStore(connection),
        info=LibraryInfoStore(connection),
        all_passages=written,
        index=FakePassageIndex(written),
    )


@dataclass
class Backend:
    """An app on a test library with its client, its runtime, and its scripted model."""

    runtime: Runtime
    app: FastAPI
    client: TestClient
    model: RecordingModel
    library: Any = None
    log_dir: Path | None = None

    def close(self) -> None:
        self.client.close()
        self.runtime.close()
        if self.library is not None:
            self.library.close()


def make_backend(runtime: Runtime, model: RecordingModel, **extra: Any) -> Backend:
    """The app of a runtime with a client that returns error answers instead of raising."""
    app = create_app(runtime=runtime)
    return Backend(runtime, app, TestClient(app, raise_server_exceptions=False), model, **extra)


def sample_backend(tmp_path: Path, items: Sequence[Any] = ()) -> Backend:
    """The real ``build_runtime`` on the ingested sample library, with the scripted model."""
    library = build_sample_library(tmp_path)
    model = recording_model(items)
    runtime = build_runtime(library.settings, chat_model=model, embeddings=make_fake_embeddings())
    assert runtime.questions_ready, runtime.problems
    return make_backend(runtime, model, library=library, log_dir=library.settings.logs_dir)


def runtime_on(
    library: WrittenLibrary | SampleLibrary,
    tmp_path: Path,
    items: Sequence[Any] = (),
    *,
    problems: tuple[RuntimeProblem, ...] = (),
    **service_options: Any,
) -> tuple[Runtime, RecordingModel, Path]:
    """A runtime put together by hand around the real question service on a library."""
    kit = make_service(library, items, tmp_path, **service_options)
    runtime = Runtime(
        library.settings,
        companies=library.companies,
        passages=library.passages,
        figures=library.figures,
        library_info=library.info,
        registry=None if problems else kit.registry,
        service=None if problems else kit.service,
        problems=problems,
    )
    return runtime, kit.model, kit.log_dir


def written_backend(
    library: WrittenLibrary,
    tmp_path: Path,
    items: Sequence[Any] = (),
    **options: Any,
) -> Backend:
    """An app on a written library, with the real question service and the scripted model."""
    runtime, model, log_dir = runtime_on(library, tmp_path, items, **options)
    return make_backend(runtime, model, library=library, log_dir=log_dir)


def lines_of(response: Any) -> list[dict[str, Any]]:
    """The JSON objects of a stream answer, one for each line."""
    text = response.text
    assert text.endswith("\n") or not text
    return [json.loads(line) for line in text.splitlines()]
