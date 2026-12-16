"""The look of the page: colours, the style block, and small pieces of markup (DD-2).

Everything here is text. The style block and the markup hold no script and load nothing
from the network (BR-U4-104). Text of the backend is escaped before it enters markup
(BR-U4-80). A style rule that names inner markup of Streamlit is for looks only: without
it the page still works.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from html import escape

from reporttrace.api.schemas import Span

PAGE_BACKGROUND = "#f3f6fa"
PANEL = "#ffffff"
BORDER = "#dbe2eb"
TEXT = "#13243d"
TEXT_SECOND = "#51647a"
BLUE = "#2a54bb"
BLUE_PALE = "#edf3ff"
EVIDENCE = "#066854"
EVIDENCE_PALE = "#edf9f4"
EVIDENCE_BORDER = "#b5e4d2"
ROW = "#e2f6ee"
ROW_LINE = "#0c8868"
MARK = "#ffe493"
MARK_TEXT = "#322506"
ERROR = "#b42318"
WARNING = "#b54708"
READY = "#067647"

# The start options of Streamlit. The launcher passes the same values (a test compares
# them), because it cannot import this package.
THEME_OPTIONS = (
    ("theme.base", "light"),
    ("theme.primaryColor", BLUE),
    ("theme.backgroundColor", PAGE_BACKGROUND),
    ("theme.secondaryBackgroundColor", PANEL),
    ("theme.textColor", TEXT),
    ("theme.font", "sans serif"),
)

# Keys of the containers that the style block names.
KEY_TOP_BAR = "rt-top-bar"
KEY_ASSISTANT = "rt-assistant"
KEY_VIEWER = "rt-viewer"
KEY_TURNS = "rt-turns"

STYLE = f"""<style>
.stApp {{ background: {PAGE_BACKGROUND}; color: {TEXT}; font-variant-numeric: tabular-nums; }}
.block-container {{ padding: 2.6rem 1.4rem 1rem 1.4rem; max-width: 1760px; }}
header[data-testid="stHeader"] {{ background: transparent; }}
section[data-testid="stSidebar"] {{ background: {PANEL}; border-right: 1px solid {BORDER}; }}
.st-key-{KEY_TOP_BAR} {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 12px;
  padding: 8px 16px; }}
.st-key-{KEY_ASSISTANT}, .st-key-{KEY_VIEWER} {{ background: {PANEL};
  border: 1px solid {BORDER}; border-radius: 14px; padding: 14px 18px 16px 18px;
  box-shadow: 0 2px 4px rgba(26, 55, 96, 0.03); }}
[class*="st-key-cite-"] button, [class*="st-key-operand-"] button {{ min-height: 24px;
  padding: 0 8px; border-radius: 6px; border: 1px solid {EVIDENCE_BORDER};
  background: {EVIDENCE_PALE}; color: {EVIDENCE}; font-weight: 650; font-size: 12px; }}
[class*="st-key-cite-"] button p, [class*="st-key-operand-"] button p {{ font-size: 12px; }}
[class*="st-key-open-"] button, [class*="st-key-hit-"] button {{ justify-content: flex-start;
  text-align: left; }}
[class*="st-key-hit-"] button p {{ text-align: left; }}
.st-key-clear, .st-key-status, .st-key-viewer-filing {{ margin-left: auto; }}
[data-testid="stChatMessageAvatarUser"] {{ background: #e3ebfd; color: {BLUE}; }}
[data-testid="stChatMessageAvatarAssistant"] {{ background: {BLUE}; color: #ffffff; }}
.st-key-viewer-filing a, .st-key-card-filing a {{ height: auto; }}
.st-key-viewer-filing a *, .st-key-card-filing a * {{ white-space: normal;
  overflow: visible; text-overflow: clip; text-align: center; }}
/* The frame and the turns follow the height of the window; the numbers of views.py
   stay as the floor when the browser cannot apply these rules. */
.st-key-{KEY_VIEWER} [data-testid="stElementContainer"]:has(> iframe),
.st-key-{KEY_VIEWER} iframe {{ height: max(360px, calc(100vh - 480px)) !important;
  flex: 0 0 auto !important; min-height: 0 !important; max-height: none !important; }}
[data-testid="stLayoutWrapper"]:has(> .st-key-{KEY_TURNS}), .st-key-{KEY_TURNS} {{
  height: max(320px, calc(100vh - 360px)) !important; flex: 0 0 auto !important;
  min-height: 0 !important; max-height: none !important; }}
.rt-brand {{ display: flex; align-items: center; gap: 9px; font-weight: 730; font-size: 20px;
  letter-spacing: -0.6px; color: {TEXT}; }}
.rt-mark {{ width: 28px; height: 28px; flex: none; border-radius: 8px; background: {BLUE};
  display: inline-flex; align-items: center; justify-content: center; }}
.rt-sheet {{ width: 12px; height: 15px; border: 1.8px solid #ffffff; border-radius: 2px;
  background: linear-gradient(#ffffff, #ffffff) 2px 5px / 5px 1.8px no-repeat,
    linear-gradient(#ffffff, #ffffff) 2px 8.5px / 5px 1.8px no-repeat; }}
.rt-scope {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; min-height: 38px;
  font-size: 14px; }}
.rt-company {{ font-weight: 650; }}
.rt-chip {{ font-size: 12px; font-weight: 600; border-radius: 5px; padding: 3px 7px; }}
.rt-ticker {{ background: #e1e7f1; color: #425576; letter-spacing: 0.6px; }}
.rt-year {{ background: #e3ebfd; color: #254fae; }}
.rt-mode {{ color: {TEXT_SECOND}; font-size: 13px; }}
.rt-status {{ display: inline-flex; align-items: center; gap: 7px; font-size: 13px;
  font-weight: 600; }}
.rt-dot {{ width: 8px; height: 8px; border-radius: 50%; }}
.rt-ready {{ color: {READY}; }} .rt-ready .rt-dot {{ background: {READY}; }}
.rt-problem {{ color: {WARNING}; }} .rt-problem .rt-dot {{ background: {WARNING}; }}
.rt-down {{ color: {ERROR}; }} .rt-down .rt-dot {{ background: {ERROR}; }}
.rt-title {{ font-size: 17px; font-weight: 680; letter-spacing: -0.3px; color: {TEXT}; }}
.rt-eyebrow {{ font-size: 11px; text-transform: uppercase; letter-spacing: 1.2px;
  color: {TEXT_SECOND}; font-weight: 660; margin-top: 6px; }}
.rt-text {{ white-space: pre-wrap; overflow-wrap: anywhere; color: {TEXT}; }}
.rt-small {{ font-size: 13px; color: {TEXT_SECOND}; white-space: pre-wrap;
  overflow-wrap: anywhere; }}
.rt-strong {{ font-weight: 650; }}
.rt-question {{ font-weight: 560; }}
.rt-label {{ display: inline-block; font-size: 12px; font-weight: 600; color: {EVIDENCE};
  background: {EVIDENCE_PALE}; border: 1px solid {EVIDENCE_BORDER}; border-radius: 5px;
  padding: 2px 7px; }}
.rt-reading {{ display: inline-block; font-size: 11px; font-weight: 650; color: {EVIDENCE};
  background: {EVIDENCE_PALE}; border-radius: 5px; padding: 1px 6px; }}
.rt-note {{ font-size: 13px; color: {TEXT_SECOND}; border-left: 3px solid {BORDER};
  padding: 4px 10px; white-space: pre-wrap; }}
.rt-head {{ font-size: 12px; font-weight: 660; color: {TEXT_SECOND};
  border-bottom: 1px solid {BORDER}; padding-bottom: 3px; }}
.rt-number {{ text-align: right; font-variant-numeric: tabular-nums; white-space: pre-wrap; }}
.rt-step-error {{ color: {ERROR}; }} .rt-step-flag {{ color: {WARNING}; }}
.rt-passage {{ font-family: Georgia, "Times New Roman", serif; font-size: 15px;
  line-height: 1.6; white-space: pre-wrap; overflow-wrap: anywhere; color: {TEXT};
  background: {PANEL}; border: 1px solid {BORDER}; border-left: 4px solid {ROW_LINE};
  border-radius: 6px; padding: 10px 14px; max-height: 260px; overflow-y: auto; }}
.rt-passage.rt-plain {{ border-left: 1px solid {BORDER}; max-height: 180px; }}
.rt-passage .rt-row {{ background: {ROW}; }}
.rt-passage mark {{ background: {MARK}; color: {MARK_TEXT}; padding: 0 1px; border-radius: 2px; }}
.rt-field {{ display: grid; grid-template-columns: 130px 1fr; gap: 2px 12px; font-size: 14px; }}
.rt-field .rt-name {{ color: {TEXT_SECOND}; }}
</style>"""

# The mark of the product: a blue square with a white sheet, drawn by the style block.
# Streamlit removes <svg> from st.html, so the mark is made of two plain elements.
BRAND_MARK = '<span class="rt-mark" aria-hidden="true"><span class="rt-sheet"></span></span>'


def block(text: str, style: str = "rt-text") -> str:
    """Text of the backend or of the page as a block that nothing can read as markup."""
    return f'<div class="{escape(style)}">{escape(text)}</div>'


def brand(name: str) -> str:
    return f'<div class="rt-brand">{BRAND_MARK}<span>{escape(name)}</span></div>'


def scope(company: str | None, ticker: str | None, years: Iterable[str], mode: str) -> str:
    """What the AI may search, for the top bar: the company, its ticker, a chip for each
    ticked year, and the mode."""
    parts: list[str] = []
    if company and ticker:
        parts.append(f'<span class="rt-company">{escape(company)}</span>')
        parts.append(f'<span class="rt-chip rt-ticker">{escape(ticker)}</span>')
        parts.extend(f'<span class="rt-chip rt-year">{escape(year)}</span>' for year in years)
    parts.append(f'<span class="rt-mode">{escape(mode)}</span>')
    return f'<div class="rt-scope">{"".join(parts)}</div>'


def status(text: str, level: str) -> str:
    """The state of the backend and the library in words, with a dot beside them."""
    return (
        f'<span class="rt-status rt-{escape(level)}"><span class="rt-dot"></span>'
        f"{escape(text)}</span>"
    )


def fields(rows: Sequence[tuple[str, str]]) -> str:
    """Pairs of a name and a value, for the head of a card."""
    cells = "".join(
        f'<span class="rt-name">{escape(name)}</span><span>{escape(value)}</span>'
        for name, value in rows
    )
    return f'<div class="rt-field">{cells}</div>'


def label(text: str) -> str:
    """Text for a place where Streamlit reads Markdown (the label of a control, a help
    text, a message box): every character that Markdown, LaTeX, or a directive of Streamlit
    would act on is escaped, also the dollar sign (BR-U4-80)."""
    return "".join(f"\\{character}" if character in _ACTIVE else character for character in text)


_ACTIVE = frozenset("\\`*_$[]<>~:#|")


def _fitting(span: Span | None, length: int) -> Span | None:
    if span is None or not 0 <= span.start < span.end <= length:
        return None
    return span


def _inside(inner: Span | None, outer: Span | None) -> bool:
    return (
        inner is not None
        and outer is not None
        and outer.start <= inner.start
        and inner.end <= outer.end
    )


def marked_passage(
    text: str,
    *,
    mark: Span | None = None,
    row: Span | None = None,
    cell: Span | None = None,
    plain: bool = False,
) -> str:
    """The stored text of a passage for the card, with the validated places tinted.

    Exactly the characters between the positions are wrapped, and no character of the text
    is changed. Positions that do not fit the text are left out, so nothing is ever marked
    at a place that was not proved (BR-U4-43).
    """
    length = len(text)
    row = _fitting(row, length)
    cell = _fitting(cell, length) if _inside(cell, row) else None
    mark = _fitting(mark, length)
    inner = cell if cell is not None else mark
    if row is not None and not _inside(inner, row):
        inner = None  # a mark outside the row cannot be nested: the row alone is tinted

    def with_mark(start: int, end: int) -> str:
        if inner is None or not (start <= inner.start and inner.end <= end):
            return escape(text[start:end])
        return (
            f"{escape(text[start : inner.start])}<mark>{escape(text[inner.start : inner.end])}"
            f"</mark>{escape(text[inner.end : end])}"
        )

    if row is not None:
        body = (
            f"{escape(text[: row.start])}"
            f'<span class="rt-row">{with_mark(row.start, row.end)}</span>'
            f"{escape(text[row.end :])}"
        )
    else:
        body = with_mark(0, length)
    style = "rt-passage rt-plain" if plain else "rt-passage"
    return f'<div class="{style}">{body}</div>'
