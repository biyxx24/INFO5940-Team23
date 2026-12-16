"""U4 on a read-only copy of the local report library: AT-U4-01 to AT-U4-06.

The backend is built by the real ``build_runtime`` on a copy of the library, with the local
embedding model and with the recording fake model in the place of the chat model. Nothing
here names a company, a year, or a number: every expectation is read from the stores of the
copy, so the tests hold for any library that the ingestion builds.
"""

from __future__ import annotations

import html
import re
import shutil
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from reporttrace.agent.answer_schema import AgentQuote
from reporttrace.agent.checking import quote_in_passage
from reporttrace.agent.tables import content_words, table_rows
from reporttrace.api.app import create_app
from reporttrace.api.locating import filed_figure_places, quote_span, row_spans
from reporttrace.api.schemas import AnswerSources
from reporttrace.domain import Figure, Passage
from reporttrace.runtime import Runtime, build_runtime
from reporttrace.storage.companies import CompanyStore
from reporttrace.storage.figures import FigureStore
from reporttrace.storage.passages import PassageStore
from reporttrace.ui.client import BackendClient
from reporttrace.ui.state import citation_target
from tests.acceptance.conftest import DATABASE, INDEX, SOURCE
from tests.conftest import make_settings
from tests.fakes.answers import make_answer
from tests.fakes.question_service import read, sentence
from tests.fakes.recording_model import RecordingModel, answer_message, recording_model
from tests.fakes.recording_model import tool_calls as calls
from tests.fakes.u4 import lines_of

_BLOCK = re.compile(
    r'<div class="passage(?: target)?" id="p-([^"]+)"><div class="eid">([^<]*)</div>'
    r'<div class="text">(.*?)</div></div>',
    re.DOTALL,
)
PASSAGES_PER_REPORT = 12
QUOTE_WORDS = 8


@dataclass
class RealBackend:
    runtime: Runtime
    client: TestClient
    model: RecordingModel
    companies: CompanyStore
    passages: PassageStore
    figures: FigureStore

    def reports(self) -> list[tuple[str, int]]:
        return [
            (company.ticker, year.fiscal_year)
            for company in self.companies.list_companies()
            for year in self.companies.list_fiscal_years(company.ticker)
        ]

    def passages_of(self, ticker: str, fiscal_year: int) -> list[Passage]:
        return [
            passage
            for section, _title in self.passages.list_section_titles(ticker, fiscal_year)
            for passage in self.passages.list_section(ticker, fiscal_year, section)
        ]


@pytest.fixture(scope="module")
def backend(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RealBackend]:
    """The app on a copy of the local library, opened as the backend opens it."""
    folder = Path(tmp_path_factory.mktemp("u4-real-library"))
    settings = make_settings(folder, embedding_backend="local")
    settings.data_dir.mkdir(parents=True)
    shutil.copy2(SOURCE / DATABASE, settings.library_path)
    shutil.copytree(SOURCE / INDEX, settings.chroma_dir)
    model = recording_model([])
    runtime = build_runtime(settings, chat_model=model)
    assert runtime.problems == (), [problem.code for problem in runtime.problems]
    assert runtime.companies is not None and runtime.passages is not None
    assert runtime.figures is not None
    client = TestClient(create_app(runtime=runtime), raise_server_exceptions=False)
    yield RealBackend(runtime, client, model, runtime.companies, runtime.passages, runtime.figures)
    client.close()
    runtime.close()


def test_at_u4_01_the_api_lists_exactly_the_companies_and_years_of_the_library(
    backend: RealBackend,
) -> None:
    """AT-U4-01: nothing of the list comes from code (BR-U4-7)."""
    listed = backend.client.get("/api/companies").json()["companies"]
    health = backend.client.get("/api/health").json()

    stored = {
        company.ticker: (
            company.name,
            {
                year.fiscal_year: (year.label, year.period_end.isoformat())
                for year in backend.companies.list_fiscal_years(company.ticker)
            },
        )
        for company in backend.companies.list_companies()
    }
    assert stored, "the local library holds no company"
    assert {company["ticker"]: company["name"] for company in listed} == {
        ticker: name for ticker, (name, _years) in stored.items()
    }
    for company in listed:
        years = stored[company["ticker"]][1]
        assert [year["fiscal_year"] for year in company["fiscal_years"]] == sorted(
            years, reverse=True
        )
        for year in company["fiscal_years"]:
            assert (year["label"], year["period_end"]) == years[year["fiscal_year"]]
    assert [company["name"].casefold() for company in listed] == sorted(
        company["name"].casefold() for company in listed
    )
    assert health["status"] == "ok" and health["questions_enabled"] is True
    assert health["companies"] == len(stored)
    assert health["reports"] == len(backend.reports())
    assert backend.model.calls == []


def test_at_u4_02_every_document_holds_every_passage_once_in_order_as_stored(
    backend: RealBackend,
) -> None:
    """AT-U4-02: every character as stored, for every report of the library (BR-U4-36)."""
    reports = backend.reports()
    assert reports
    for ticker, fiscal_year in reports:
        stored = backend.passages_of(ticker, fiscal_year)
        answer = backend.client.get(f"/api/reports/{ticker}/{fiscal_year}/document")

        assert answer.status_code == 200, (ticker, fiscal_year)
        blocks = _BLOCK.findall(answer.text)
        assert [block[0] for block in blocks] == [passage.evidence_id for passage in stored]
        assert len({block[0] for block in blocks}) == len(blocks) == len(stored) > 0
        for (anchor, shown_id, text), passage in zip(blocks, stored, strict=True):
            assert anchor == shown_id == passage.evidence_id
            assert html.unescape(text) == passage.text, passage.evidence_id
        assert "<script" not in answer.text.lower() and "<mark" not in answer.text
        report = backend.client.get(f"/api/reports/{ticker}/{fiscal_year}").json()
        assert report["passage_count"] == len(stored)


def _quote_from(passage: Passage) -> str | None:
    """Words cut from the stored text that U2 accepts as a quote of the passage."""
    words = passage.text.split()
    for start in range(0, max(len(words) - QUOTE_WORDS, 0) + 1, 5):
        quote = " ".join(words[start : start + QUOTE_WORDS])
        if quote_in_passage(quote, passage.text) and quote_span(quote, passage.text):
            return quote
    return None


def _sample(passages: list[Passage], count: int) -> list[Passage]:
    step = max(len(passages) // count, 1)
    return passages[::step][:count]


def test_at_u4_03_cut_words_are_found_and_marked_at_their_exact_positions(
    backend: RealBackend,
) -> None:
    """AT-U4-03: the marked characters in the document are the quoted words (BR-U4-45)."""
    checked = 0
    for ticker, fiscal_year in backend.reports():
        for passage in _sample(backend.passages_of(ticker, fiscal_year), PASSAGES_PER_REPORT):
            quote = _quote_from(passage)
            if quote is None:
                continue  # a passage without eight words in a row that U2 accepts
            span = quote_span(quote, passage.text)
            assert span is not None
            cut = passage.text[span.start : span.end]
            assert " ".join(cut.split()) == " ".join(quote.split())

            page = backend.client.get(
                f"/api/reports/{ticker}/{fiscal_year}/document",
                params={"evidence_id": passage.evidence_id, "mark": f"{span.start}-{span.end}"},
            )

            assert page.status_code == 200, passage.evidence_id
            marked = re.findall(r"<mark>(.*?)</mark>", page.text, re.DOTALL)
            assert [html.unescape(text) for text in marked] == [cut], passage.evidence_id
            assert f'<div class="passage target" id="p-{passage.evidence_id}">' in page.text
            checked += 1
        assert checked > 0, (ticker, fiscal_year)
    assert checked >= len(backend.reports())


def test_at_u4_04_every_table_row_is_found_again_in_the_stored_text(
    backend: RealBackend,
) -> None:
    """AT-U4-04: every row that U3 reads in every passage of the library (BR-U4-47)."""
    rows = 0
    for ticker, fiscal_year in backend.reports():
        for passage in backend.passages_of(ticker, fiscal_year):
            for row in table_rows(passage.text):
                spans = row_spans(row, passage.text)
                assert spans, (passage.evidence_id, row.line)
                for span in spans:
                    found = " ".join(passage.text[span.start : span.end].split())
                    assert found == row.line, passage.evidence_id
                rows += 1
    assert rows > 0


def _first_report_with_text(backend: RealBackend) -> tuple[str, int, str, Passage, str]:
    """A report, one of its sections, the first passage of the section, and a quote."""
    for ticker, fiscal_year in backend.reports():
        for section, _title in backend.passages.list_section_titles(ticker, fiscal_year):
            passages = backend.passages.list_section(ticker, fiscal_year, section)
            if not passages or not section.startswith("Item"):
                continue
            quote = _quote_from(passages[0])
            if quote is not None:
                return ticker, fiscal_year, section, passages[0], quote
    raise AssertionError("the local library holds no passage that can be quoted")


def test_at_u4_05_the_citations_of_an_answer_open_real_passages(backend: RealBackend) -> None:
    """AT-U4-05: scripted model, real tools, real answer check; every document address
    returns a page with the anchor of the citation (BR-U4-24)."""
    ticker, fiscal_year, section, passage, quote = _first_report_with_text(backend)
    backend.model.items.extend(
        [
            calls(read(section, fiscal_year)),
            answer_message(
                make_answer(
                    answer=[
                        sentence(
                            "The report describes this topic in the section that was read.",
                            passage.evidence_id,
                            topic="the section",
                        )
                    ],
                    quotes=[
                        AgentQuote(text=quote, evidence_id=passage.evidence_id, topic="the section")
                    ],
                )
            ),
        ]
    )
    client = BackendClient(http=backend.client)

    answer = backend.client.post(
        "/api/questions",
        json={
            "question": "What does this section say?",
            "ticker": ticker,
            "fiscal_years": [fiscal_year],
        },
    )
    final = lines_of(answer)[-1]

    assert final["type"] == "answer", final
    assert [s["citations"] for s in final["answer"]["sentences"]] == [[passage.evidence_id]]
    assert [q["evidence_id"] for q in final["answer"]["quotes"]] == [passage.evidence_id]
    assert len(backend.model.calls) == 2
    sources = AnswerSources.model_validate(final["sources"])
    assert sources.complete and sources.quote_marks[0].found
    item = sources.items[passage.evidence_id]
    assert (item.kind, item.found, item.ticker, item.report_year) == (
        "passage",
        True,
        ticker,
        fiscal_year,
    )
    for quote_index in (None, 0):
        target = citation_target(item, sources, quote_index)
        assert target is not None and item.ticker is not None and item.report_year is not None
        url = client.document_url(
            item.ticker,
            item.report_year,
            evidence_id=target.evidence_id,
            mark=target.mark,
            counter=1,
        )
        address, fragment = url.split("#")
        page = backend.client.get(address)
        assert page.status_code == 200
        assert fragment == f"p-{passage.evidence_id}" and f'id="{fragment}"' in page.text
        marked = [html.unescape(m) for m in re.findall(r"<mark>(.*?)</mark>", page.text, re.S)]
        if quote_index is None:
            assert marked == []
        else:
            assert len(marked) == 1 and " ".join(marked[0].split()) == " ".join(quote.split())
    card = client.evidence(passage.evidence_id)
    assert card.text == passage.text and card.filing_url == passage.filing_url
    assert card.filing_url.startswith("https://www.sec.gov/")


_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_FACTORS = (Decimal(1), Decimal(1000), Decimal(1_000_000), Decimal(1_000_000_000))


def _amounts(text: str) -> set[Decimal]:
    found: set[Decimal] = set()
    for token in _NUMBER.findall(text):
        try:
            found.add(Decimal(token.replace(",", "")))
        except InvalidOperation:
            continue
    return found


def _all_figures(backend: RealBackend) -> list[Figure]:
    figures: dict[str, Figure] = {}
    for company in backend.companies.list_companies():
        years = [y.fiscal_year for y in backend.companies.list_fiscal_years(company.ticker)]
        wanted = sorted({year - back for year in years for back in range(0, 4)})
        for line_item in backend.figures.line_item_labels():
            for figure in backend.figures.find(company.ticker, line_item, wanted):
                figures[figure.figure_id] = figure
    return list(figures.values())


def test_at_u4_06_every_located_row_passes_the_checks_one_by_one(backend: RealBackend) -> None:
    """AT-U4-06 (priority 2): the rows that the location rule returns for the figures of
    the library, checked again without the code of the rule (BR-U4-49)."""
    labels = backend.figures.line_item_labels()
    reports = set(backend.reports())
    figures = _all_figures(backend)
    assert figures
    located = 0
    for figure in figures:
        if (figure.ticker, figure.source_fiscal_year) not in reports:
            continue
        passages = backend.passages_of(figure.ticker, figure.source_fiscal_year)
        places = filed_figure_places(figure, labels.get(figure.line_item, ""), passages)
        for place in places:
            passage = place.passage
            # The report of the row is the source report of the figure.
            assert (passage.ticker, passage.fiscal_year) == (
                figure.ticker,
                figure.source_fiscal_year,
            )
            row = passage.text[place.row.start : place.row.end]
            # The amount: a number of the row, times one scale, is the filed value.
            wanted = abs(figure.value)
            assert any(
                amount * factor == wanted for amount in _amounts(row) for factor in _FACTORS
            ), (figure.figure_id, row)
            if place.cell is not None:
                assert place.row.start <= place.cell.start < place.cell.end <= place.row.end
                cell = passage.text[place.cell.start : place.cell.end]
                assert any(
                    amount * factor == wanted for amount in _amounts(cell) for factor in _FACTORS
                ), (figure.figure_id, cell)
            # The label: the row shares a word with the filed label or the line item.
            words = content_words(figure.filed_label) | content_words(
                labels.get(figure.line_item, "")
            )
            assert words & content_words(row), (figure.figure_id, row)
            # The year: the passage writes the fiscal year of the figure in a heading.
            assert str(figure.fiscal_year) in passage.text, figure.figure_id
        if places:
            # The same place is what the endpoint answers.
            located += 1
            body = backend.client.get(f"/api/figures/{figure.figure_id}/location").json()
            assert body["located"] is True and body["places"] == len(places)
            assert body["evidence_id"] == places[0].passage.evidence_id
            assert (body["ticker"], body["fiscal_year"]) == (
                figure.ticker,
                figure.source_fiscal_year,
            )
    # A figure that is not located keeps its card (BR-U4-50); the rule may locate none.
    assert 0 <= located <= len(figures)
