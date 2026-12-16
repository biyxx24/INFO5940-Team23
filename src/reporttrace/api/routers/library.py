"""The Report Library and the Document Viewer: companies, reports, and document pages.

Every endpoint only reads the local library (BR-U4-39, BR-U4-102).
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Path, Query, Request
from fastapi.responses import HTMLResponse

from reporttrace.api.dependencies import RuntimeDep, require_library
from reporttrace.api.document import DEFAULT_ZOOM, WIDTH_PAGE, document_headers, render_document
from reporttrace.api.errors import EVIDENCE_NOT_FOUND, ApiError, validation_error
from reporttrace.api.reports import search_report
from reporttrace.api.schemas import (
    SEARCH_MAX_LENGTH,
    SEARCH_MIN_LENGTH,
    SPAN_PATTERN,
    ZOOM_LEVELS,
    CompaniesResponse,
    CompanySchema,
    FiscalYearSchema,
    ReportResponse,
    SearchResponse,
    Span,
)
from reporttrace.domain import (
    EVIDENCE_ID_PATTERN,
    MAX_FISCAL_YEAR,
    MIN_FISCAL_YEAR,
    TICKER_PATTERN,
)

router = APIRouter(prefix="/api", tags=["library"])

TickerPath = Annotated[str, Path(pattern=TICKER_PATTERN)]
YearPath = Annotated[int, Path(ge=MIN_FISCAL_YEAR, le=MAX_FISCAL_YEAR)]
SpanQuery = Annotated[str | None, Query(pattern=SPAN_PATTERN)]

INSIDE_PASSAGE = "must lie inside the text of the passage"
NEEDS_EVIDENCE = "needs evidence_id"


@router.get("/companies", response_model=CompaniesResponse)
def list_companies(request: Request, runtime: RuntimeDep) -> CompaniesResponse:
    """Every company of the library by name, each with its fiscal years newest first
    (BR-U4-34)."""
    library = require_library(request, runtime)
    companies = sorted(
        library.companies.list_companies(), key=lambda item: (item.name.casefold(), item.ticker)
    )
    return CompaniesResponse(
        companies=[
            CompanySchema(
                ticker=company.ticker,
                name=company.name,
                fiscal_years=[
                    FiscalYearSchema(
                        fiscal_year=year.fiscal_year, label=year.label, period_end=year.period_end
                    )
                    for year in sorted(
                        library.companies.list_fiscal_years(company.ticker),
                        key=lambda item: item.fiscal_year,
                        reverse=True,
                    )
                ],
            )
            for company in companies
        ]
    )


@router.get("/reports/{ticker}/{fiscal_year}", response_model=ReportResponse)
def get_report(
    ticker: TickerPath, fiscal_year: YearPath, request: Request, runtime: RuntimeDep
) -> ReportResponse:
    """The facts of one report and its sections in the order of the library (BR-U4-35)."""
    library = require_library(request, runtime)
    report = library.reports.get(library.companies, library.passages, ticker, fiscal_year)
    return report.response()


def _span(name: str, value: str | None, length: int) -> Span | None:
    """A span of the query, checked against the text it must lie in (BR-U4-38)."""
    if value is None:
        return None
    start, end = (int(part) for part in value.split("-"))
    if not 0 <= start < end <= length:
        raise validation_error(name, INSIDE_PASSAGE)
    return Span(start=start, end=end)


@router.get("/reports/{ticker}/{fiscal_year}/document", response_class=HTMLResponse)
def get_document(
    ticker: TickerPath,
    fiscal_year: YearPath,
    request: Request,
    runtime: RuntimeDep,
    evidence_id: Annotated[str | None, Query(pattern=EVIDENCE_ID_PATTERN)] = None,
    mark: SpanQuery = None,
    row: SpanQuery = None,
    cell: SpanQuery = None,
    n: Annotated[int, Query(ge=0, le=999_999)] = 0,
    find: Annotated[
        str | None, Query(min_length=SEARCH_MIN_LENGTH, max_length=SEARCH_MAX_LENGTH)
    ] = None,
    zoom: int = DEFAULT_ZOOM,
    width: Literal["page", "fit"] = WIDTH_PAGE,
) -> HTMLResponse:
    """The page of one report, with the validated marks (BR-U4-36 to BR-U4-38).

    ``n`` is a counter of the page: it is not used here, and a new value makes the browser
    load the frame again.
    """
    if zoom not in ZOOM_LEVELS:
        raise validation_error("zoom", "is not one of the allowed values")
    library = require_library(request, runtime)
    report = library.reports.get(library.companies, library.passages, ticker, fiscal_year)
    spans: dict[str, Span | None] = {"mark": None, "row": None, "cell": None}
    if evidence_id is None:
        for name, value in (("mark", mark), ("row", row), ("cell", cell)):
            if value is not None:
                raise validation_error(name, NEEDS_EVIDENCE)
    else:
        passage = report.passage(evidence_id)
        if passage is None:
            raise ApiError(EVIDENCE_NOT_FOUND)
        length = len(passage.text)
        spans = {
            "mark": _span("mark", mark, length),
            "row": _span("row", row, length),
            "cell": _span("cell", cell, length),
        }
        row_span, cell_span = spans["row"], spans["cell"]
        if cell_span is not None and (
            row_span is None
            or not (row_span.start <= cell_span.start and cell_span.end <= row_span.end)
        ):
            raise validation_error("cell", "must lie inside row")
    html = render_document(
        report,
        evidence_id=evidence_id,
        mark=spans["mark"],
        row=spans["row"],
        cell=spans["cell"],
        find=find,
        zoom=zoom,
        width=width,
    )
    return HTMLResponse(html, headers=document_headers(library.settings))


@router.get("/reports/{ticker}/{fiscal_year}/search", response_model=SearchResponse)
def search(
    ticker: TickerPath,
    fiscal_year: YearPath,
    request: Request,
    runtime: RuntimeDep,
    q: Annotated[str, Query(min_length=SEARCH_MIN_LENGTH, max_length=SEARCH_MAX_LENGTH)],
) -> SearchResponse:
    """The hits of a text in one report, with the case ignored (BR-U4-120, priority 2)."""
    library = require_library(request, runtime)
    report = library.reports.get(library.companies, library.passages, ticker, fiscal_year)
    return search_report(report, q)
