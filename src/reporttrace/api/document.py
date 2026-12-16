"""The document page of the viewer: one report as the library stores it (BR-U4-36, BR-U4-37).

The page is written by Python. Every stored character is escaped, so report text that looks
like markup is shown as text. The page holds no script, no form, no link, no image, no
frame, and no outside resource; its one style block is inside the page. Marks wrap exactly
the characters between validated positions and change no character (BR-U4-51).

No value of a request parameter is written into the page: the marks are stored text, and
the size and the width select fixed pieces of the style.
"""

from __future__ import annotations

from html import escape
from itertools import pairwise
from typing import Final

from reporttrace.api.reports import ComposedReport, find_spans
from reporttrace.api.schemas import FORM_NAME, ZOOM_LEVELS, Span, year_label
from reporttrace.domain import Passage
from reporttrace.settings import Settings

STORED_NOTE = (
    "Text as stored in the ReportTrace library. The layout of the original filing is not shown."
)
PASSAGE_ANCHOR = "p-"
SECTION_ANCHOR = "s-"
DEFAULT_ZOOM = 100
WIDTH_PAGE: Final = "page"
WIDTH_FIT: Final = "fit"

# Fixed pieces of the style, chosen by the validated parameters (BR-U4-121).
_ZOOM_STYLE = {level: f"font-size: {level}%;" for level in ZOOM_LEVELS}
_WIDTH_STYLE = {WIDTH_PAGE: "max-width: 46rem;", WIDTH_FIT: "max-width: none;"}

_STYLE = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
html { background: #ffffff; }
body { margin: 0; padding: 0 18px 48px; color: #13243d; background: #ffffff;
  font-family: Georgia, "Times New Roman", serif; line-height: 1.58; __ZOOM__ }
.sheet { margin: 0 auto; __WIDTH__ }
.top { padding: 16px 0 12px; border-bottom: 1px solid #dbe2eb; margin-bottom: 6px;
  font-family: "Segoe UI", system-ui, Arial, sans-serif; }
.top .company { font-size: 1.12em; font-weight: 600; }
.top .facts { color: #51647a; font-size: 0.9em; margin-top: 2px; }
.top .note { color: #51647a; font-size: 0.8em; margin-top: 6px; }
h2 { font-family: "Segoe UI", system-ui, Arial, sans-serif; font-size: 1.02em;
  color: #13243d; margin: 26px 0 8px; padding: 6px 0; border-bottom: 1px solid #dbe2eb;
  scroll-margin-top: 8px; }
.passage { margin: 0 0 10px; padding: 6px 10px 6px 12px; border-left: 3px solid transparent;
  border-radius: 4px; scroll-margin-top: 12px; }
.passage .eid { font-family: "Segoe UI", system-ui, Arial, sans-serif;
  font-size: 0.68em; letter-spacing: 0.02em; color: #8493a6; margin-bottom: 2px;
  font-variant-numeric: tabular-nums; }
.passage .text { white-space: pre-wrap; overflow-wrap: anywhere;
  font-variant-numeric: tabular-nums; }
.passage.target { border-left-color: #0c8868; background: #edf9f4; }
.passage.target .eid { color: #066854; font-weight: 600; }
.row { background: #e2f6ee; box-shadow: inset 0 -2px 0 #0c8868; }
mark { background: #ffe493; color: #322506; border-radius: 2px; padding: 0 1px; }
mark.found { background: #fff2c4; }
"""


def document_headers(settings: Settings) -> dict[str, str]:
    """The response headers of the document (BR-U4-37): nothing can run or load, and only
    the page of ReportTrace may frame it."""
    port = settings.page_port
    return {
        "Content-Security-Policy": (
            "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; "
            f"form-action 'none'; frame-ancestors http://127.0.0.1:{port} http://localhost:{port}"
        ),
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Cache-Control": "no-store",
    }


def passage_anchor(evidence_id: str) -> str:
    return f"{PASSAGE_ANCHOR}{evidence_id}"


def section_anchor(index: int) -> str:
    return f"{SECTION_ANCHOR}{index}"


def _inside(span: Span | None, start: int, end: int) -> bool:
    return span is not None and span.start <= start and end <= span.end


def marked_text(
    text: str,
    *,
    mark: Span | None = None,
    row: Span | None = None,
    cell: Span | None = None,
    found: list[Span] | None = None,
) -> str:
    """The escaped text with the marks around the characters of the spans.

    Taking the tags away and unescaping gives back the stored text exactly.
    """
    spans = [span for span in (mark, row, cell, *(found or [])) if span is not None]
    cuts = sorted({0, len(text), *(place for span in spans for place in (span.start, span.end))})
    pieces: list[str] = []
    for start, end in pairwise(cuts):
        piece = escape(text[start:end])
        if _inside(mark, start, end) or _inside(cell, start, end):
            piece = f"<mark>{piece}</mark>"
        elif any(_inside(span, start, end) for span in found or []):
            piece = f'<mark class="found">{piece}</mark>'
        if _inside(row, start, end):
            piece = f'<span class="row">{piece}</span>'
        pieces.append(piece)
    return "".join(pieces)


def _passage_block(
    passage: Passage,
    *,
    is_target: bool,
    mark: Span | None,
    row: Span | None,
    cell: Span | None,
    find: str | None,
) -> str:
    found = find_spans(passage.text, find) if find else None
    text = marked_text(
        passage.text,
        mark=mark if is_target else None,
        row=row if is_target else None,
        cell=cell if is_target else None,
        found=found,
    )
    classes = "passage target" if is_target else "passage"
    evidence_id = escape(passage.evidence_id)
    return (
        f'<div class="{classes}" id="{escape(passage_anchor(passage.evidence_id))}">'
        f'<div class="eid">{evidence_id}</div>'
        f'<div class="text">{text}</div></div>'
    )


def render_document(
    report: ComposedReport,
    *,
    evidence_id: str | None = None,
    mark: Span | None = None,
    row: Span | None = None,
    cell: Span | None = None,
    find: str | None = None,
    zoom: int = DEFAULT_ZOOM,
    width: str = WIDTH_PAGE,
) -> str:
    """Write the page of one report. The caller has validated every argument (BR-U4-38)."""
    style = _STYLE.replace("__ZOOM__", _ZOOM_STYLE.get(zoom, _ZOOM_STYLE[DEFAULT_ZOOM])).replace(
        "__WIDTH__", _WIDTH_STYLE.get(width, _WIDTH_STYLE[WIDTH_PAGE])
    )
    company = escape(report.company.name)
    year = escape(year_label(report.year.label, report.year.period_end))
    parts = [
        "<!DOCTYPE html>",
        '<html lang="en"><head><meta charset="utf-8">',
        f"<title>{company} - Form {FORM_NAME} - {year}</title>",
        f"<style>{style}</style></head>",
        '<body><div class="sheet">',
        '<div class="top">',
        f'<div class="company">{company}</div>',
        f'<div class="facts">Form {FORM_NAME} &middot; {year}</div>',
        f'<div class="note">{escape(STORED_NOTE)}</div>',
        "</div>",
    ]
    for section in report.sections:
        parts.append(f'<h2 id="{section_anchor(section.index)}">{escape(section.heading)}</h2>')
        parts.extend(
            _passage_block(
                passage,
                is_target=passage.evidence_id == evidence_id,
                mark=mark,
                row=row,
                cell=cell,
                find=find,
            )
            for passage in section.passages
        )
    parts.append("</div></body></html>")
    return "\n".join(parts)
