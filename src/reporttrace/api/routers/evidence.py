"""The sources behind a citation: a passage with its neighbours, and a filed figure.

Both are read from the library by their ID, so a citation of any turn can be opened at any
time (BR-U4-90).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path, Request

from reporttrace.api.dependencies import Library, RuntimeDep, require_library
from reporttrace.api.errors import EVIDENCE_NOT_FOUND, FIGURE_NOT_FOUND, ApiError
from reporttrace.api.locating import filed_figure_places
from reporttrace.api.schemas import (
    EvidenceContextResponse,
    EvidenceResponse,
    FigureLocationResponse,
    FigureResponse,
    PassageBrief,
    grouped_number,
    plain_number,
)
from reporttrace.domain import (
    EVIDENCE_ID_PATTERN,
    FIGURE_ID_PATTERN,
    Figure,
    FiscalYear,
    Passage,
)

router = APIRouter(prefix="/api", tags=["evidence"])

EvidencePath = Annotated[str, Path(pattern=EVIDENCE_ID_PATTERN)]
FigurePath = Annotated[str, Path(pattern=FIGURE_ID_PATTERN)]


def _passage(library: Library, evidence_id: str) -> Passage:
    passage = library.passages.get(evidence_id)
    if passage is None:
        raise ApiError(EVIDENCE_NOT_FOUND)
    return passage


def _figure(library: Library, figure_id: str) -> Figure:
    figure = library.figures.get(figure_id)
    if figure is None:
        raise ApiError(FIGURE_NOT_FOUND)
    return figure


def _company_name(library: Library, ticker: str) -> str:
    company = library.companies.get_company(ticker)
    return company.name if company is not None else ticker


def _year(library: Library, ticker: str, fiscal_year: int) -> FiscalYear | None:
    """The fiscal year as the library labels it, or ``None`` when it has no such report."""
    years = library.companies.list_fiscal_years(ticker)
    return next((year for year in years if year.fiscal_year == fiscal_year), None)


def _brief(passage: Passage | None) -> PassageBrief | None:
    if passage is None:
        return None
    return PassageBrief(
        evidence_id=passage.evidence_id,
        section=passage.section,
        position=passage.position,
        text=passage.text,
    )


@router.get("/evidence/{evidence_id}", response_model=EvidenceResponse)
def get_evidence(
    evidence_id: EvidencePath, request: Request, runtime: RuntimeDep
) -> EvidenceResponse:
    """One stored passage with what the card shows beside it (BR-U4-53)."""
    library = require_library(request, runtime)
    passage = _passage(library, evidence_id)
    year = _year(library, passage.ticker, passage.fiscal_year)
    titles = dict(library.passages.list_section_titles(passage.ticker, passage.fiscal_year))
    return EvidenceResponse(
        evidence_id=passage.evidence_id,
        ticker=passage.ticker,
        company_name=_company_name(library, passage.ticker),
        fiscal_year=passage.fiscal_year,
        fiscal_year_label=year.label if year else None,
        period_end=year.period_end if year else None,
        section=passage.section,
        section_title=titles.get(passage.section) or None,
        position=passage.position,
        text=passage.text,
        filing_url=passage.filing_url,
    )


@router.get("/evidence/{evidence_id}/context", response_model=EvidenceContextResponse)
def get_evidence_context(
    evidence_id: EvidencePath, request: Request, runtime: RuntimeDep
) -> EvidenceContextResponse:
    """The passage before and the passage after, in the same section (BR-U4-54)."""
    library = require_library(request, runtime)
    passage = _passage(library, evidence_id)
    before, after = library.passages.neighbours(passage.evidence_id)
    return EvidenceContextResponse(
        evidence_id=passage.evidence_id, before=_brief(before), after=_brief(after)
    )


@router.get("/figures/{figure_id}", response_model=FigureResponse)
def get_figure(figure_id: FigurePath, request: Request, runtime: RuntimeDep) -> FigureResponse:
    """One filed value with its source report (BR-U4-56). The value is sent as filed."""
    library = require_library(request, runtime)
    figure = _figure(library, figure_id)
    year = _year(library, figure.ticker, figure.fiscal_year)
    source = _year(library, figure.ticker, figure.source_fiscal_year)
    labels = library.figures.line_item_labels()
    return FigureResponse(
        figure_id=figure.figure_id,
        ticker=figure.ticker,
        company_name=_company_name(library, figure.ticker),
        line_item=figure.line_item,
        line_item_label=labels.get(figure.line_item, figure.line_item),
        filed_label=figure.filed_label,
        fiscal_year=figure.fiscal_year,
        fiscal_year_label=year.label if year else None,
        period_start=figure.period_start,
        period_end=figure.period_end,
        value=plain_number(figure.value),
        value_text=grouped_number(figure.value),
        unit=figure.unit,
        source_fiscal_year=figure.source_fiscal_year,
        source_report_label=source.label if source else None,
        filing_url=figure.filing_url,
    )


@router.get("/figures/{figure_id}/location", response_model=FigureLocationResponse)
def get_figure_location(
    figure_id: FigurePath, request: Request, runtime: RuntimeDep
) -> FigureLocationResponse:
    """The row of the source report that matches a filed figure in every check, or
    ``located`` false (BR-U4-49, BR-U4-50, priority 2). Only the report of the same company
    and of the source fiscal year of the figure is read."""
    library = require_library(request, runtime)
    figure = _figure(library, figure_id)
    not_located = FigureLocationResponse(
        figure_id=figure.figure_id,
        located=False,
        ticker=None,
        fiscal_year=None,
        evidence_id=None,
        row=None,
        cell=None,
        places=0,
    )
    if library.companies.get_filing(figure.ticker, figure.source_fiscal_year) is None:
        return not_located
    report = library.reports.get(
        library.companies, library.passages, figure.ticker, figure.source_fiscal_year
    )
    label = library.figures.line_item_labels().get(figure.line_item, "")
    places = filed_figure_places(figure, label, report.passages())
    if not places:
        return not_located
    first = places[0]
    return FigureLocationResponse(
        figure_id=figure.figure_id,
        located=True,
        ticker=first.passage.ticker,
        fiscal_year=first.passage.fiscal_year,
        evidence_id=first.passage.evidence_id,
        row=first.row,
        cell=first.cell,
        places=len(places),
    )
