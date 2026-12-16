"""Every fixed text of the page (BR-U4-79).

The page shows English only and translates nothing. Words in braces are filled in from
data of the backend. Text that comes from the backend (names, labels, section titles, step
descriptions, answers, error messages) is shown as it arrives and is not listed here.
"""

from __future__ import annotations

# --- Top bar and status ---------------------------------------------------------------------

APP_NAME = "ReportTrace"
TAGLINE = "AI-Powered Financial Research Workspace"
PAGE_TITLE = "ReportTrace - AI-Powered Financial Research Workspace"
LIBRARY_TOGGLE = "Report library"
LIBRARY_TOGGLE_HELP = "Open or close the Report Library"
MODE_SINGLE = "Single-Year"
MODE_COMPARISON = "Comparison"
MODE_NONE = "No report selected"
STATUS_READY = "Library ready"
STATUS_PROBLEM = "Library problem"
STATUS_DOWN = "Backend not reachable"
STATUS_FACTS = "Companies: {companies}. Reports: {reports}. Library built: {built}."
STATUS_BUILT_UNKNOWN = "not recorded"
STATUS_QUESTIONS_OFF = "Questions are not accepted until the problem is solved."
STATUS_PROBLEM_LINE = "Problem: {message}"
STATUS_RECOVERY_LINE = "To recover: {recovery}"
RETRY = "Retry"
BAD_ADDRESS = (
    "The address of the backend is not on this laptop. ReportTrace talks only to "
    "http://127.0.0.1 or http://localhost. Start it with the command uv run reporttrace."
)

# --- Report Library -------------------------------------------------------------------------

LIBRARY_TITLE = "Report Library"
LIBRARY_SEARCH = "Search name or ticker"
LIBRARY_NO_MATCH = "No company matches this search."
LIBRARY_EMPTY = "The library holds no report."
COMPANY_HEADING = "{name} ({ticker})"
REPORT_ENDED = "ended {date}"
REPORT_READING = "reading"
REPORT_TICK_HELP = "Let the AI search this report"
REPORT_OPEN_HELP = "Open this report in the viewer"
MAY_SEARCH = "AI may search:"
MAY_SEARCH_NOTHING = "nothing - tick at least one fiscal year"
TICKED_COUNT = "{count} of 3 years ticked"
LEGEND = "A tick lets the AI search a report. A click on its name opens it in the viewer."
MAX_YEARS = "You can select at most 3 fiscal years. Untick one first."
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
DATE = "{month} {day}, {year}"

# --- Document Viewer ------------------------------------------------------------------------

VIEWER_TITLE = "Document Viewer"
FORM_NAME = "Form 10-K"
DOCUMENT_TITLE = "{company} - {form} - {label}"
VIEWER_STORED = (
    "Text as stored in the ReportTrace library. The layout of the original filing is not shown."
)
VIEWER_YEARS = "Fiscal year"
SECTION = "Section"
SECTION_OPTION = "{label} - {title}"
PREVIOUS = "Previous"
NEXT = "Next"
BACK = "Back"
BACK_HELP = "Back to the previous evidence or place"
OPEN_SEC = "Open the original filing on sec.gov"
FILING_ADDRESS = "Address of the filing: {url}"
WELCOME_TITLE = "Start here"
WELCOME_1 = "1. Open a company in the Report Library."
WELCOME_2 = "2. Tick the fiscal years that the AI may search (1 to 3)."
WELCOME_3 = "3. Ask a question. Click a citation to see its source here."
NO_DOCUMENT = "No report is open. Click the name of a report in the Report Library."
FISCAL_YEAR_GENERAL = "fiscal year {year}"
TEXT_MODE = "The document frame is switched off. The passages are shown as text."
TEXT_MODE_TARGET = "Cited passage"

# Priority 2: tools of the viewer.
VIEW_OPTIONS = "Find and view options"
FIND = "Find in this report"
FIND_HELP = "2 to 100 characters. The case is ignored."
FIND_LENGTH = "Type 2 to 100 characters to search."
FIND_NONE = "This report does not hold this text."
FIND_COUNT = "{count} places found"
FIND_TRUNCATED = "Only the first {count} places are listed."
FIND_HIT = "{section}: {snippet}"
ZOOM = "Text size"
ZOOM_OPTION = "{percent}%"
FIT = "Fit the text to the width"
ENLARGE = "Enlarge the viewer"
RESTORE = "Restore the layout"

# --- Evidence Card --------------------------------------------------------------------------

CARD_TITLE = "Evidence"
CARD_HEADING = "Evidence [{number}] - {kind}"
CARD_HEADING_PLAIN = "Evidence - {kind}"
KIND_PASSAGE = "Passage"
KIND_QUOTED_FIGURE = "Quoted from the report"
KIND_FIGURE = "Filed figure"
KIND_CALCULATION = "Calculation"
MARK_WHOLE = "The cited passage is shown as a whole. The answer names no exact words."
MARK_QUOTE = "The highlighted words are the quote."
MARK_QUOTE_MISSING = (
    "The quoted words could not be marked in this passage. The passage is shown as a whole."
)
MARK_CELL = "The row and the fiscal-year column are confirmed by the table heading."
MARK_ROW = (
    "The row and the fiscal-year column are confirmed. The value stands more than once in the row."
)
MARK_VALUE = (
    "The value is marked where the passage writes it. The row and the column are not confirmed."
)
MARK_VALUE_MISSING = "The value could not be marked. The passage is shown as a whole."
FIGURE_NOT_LOCATED = (
    "This value comes from the company's filed financial data. Its place in the report text "
    "was not located."
)
FIGURE_LOCATED = (
    "This row of the report matches the filed value: label, fiscal year, scale, and amount agree."
)
FIGURE_PLACES = "{count} rows of this report match; the first is shown."
FIGURE_FILED_IN = "Filed in the {label} report."
FIELD_COMPANY = "Company"
FIELD_SECTION = "Section"
FIELD_ID = "ID"
FIELD_LABEL = "Filed label"
FIELD_LINE_ITEM = "Line item"
FIELD_YEAR = "Fiscal year"
FIELD_VALUE = "Value as filed"
FIELD_PERIOD = "Period"
FIELD_SOURCE_REPORT = "Source report"
PERIOD_RANGE = "{start} to {end}"
PERIOD_AT = "at {end}"
OPEN_SOURCE_REPORT = "Open the source report"
CALC_SAYS = "Calculated by ReportTrace from the inputs below."
CALC_NO_INPUTS = "The inputs of this calculation cannot be listed."
CALC_FORMULA = "Formula"
CALC_RESULT = "Result"
CALC_INPUTS = "Inputs"
CALC_BASED_ON_QUOTED = "based on a quoted figure"
CALC_OPEN_INPUT = "Open this input"
SHOW_CONTEXT = "Show the passages before and after"
CONTEXT_BEFORE = "Passage before"
CONTEXT_AFTER = "Passage after"
CONTEXT_FIRST = "This is the first passage of the section."
CONTEXT_LAST = "This is the last passage of the section."
SOURCE_LINE = "Source details"
SOURCE_LINE_PASSAGE = "{company} | {form} | {year} | {section} | {id} | {url}"
SOURCE_LINE_FIGURE = "{company} | {form} | {year} | {label} | {id} | {url}"
EVIDENCE_NOT_FOUND = "Evidence not found"
EVIDENCE_GONE = "The library does not hold this source any more."
CLOSE_CARD = "Close"

# --- Assistant ------------------------------------------------------------------------------

ASSISTANT_TITLE = "AI Research Assistant"
USING = "Using: {company} ({ticker}) - {years} - {mode}"
USING_NONE = "Using: no report selected"
CLEAR = "Clear Conversation"
WELCOME_CHAT = (
    "Ask a question about the selected reports. Every statement in an answer links to its source."
)
INPUT_PLACEHOLDER = "Ask about the selected reports"
INPUT_NO_YEAR = "Tick at least one fiscal year to ask a question."
INPUT_BUSY = "ReportTrace is working on your question."
INPUT_NOT_READY = "Questions are not available until the library problem is solved."
QUESTION_EMPTY = "Type a question first."
QUESTION_TOO_LONG = "A question can have at most 1,000 characters."
WORKING = "Working ..."
STEPS_TITLE = "Research steps ({count})"
STEP_LINE = "{index}. {description}"
STEP_TOOL_ERROR = "Tool error"
STEP_SECOND_ATTEMPT = "Second attempt"
STEP_LIMIT = "Search limit reached"
BASED_ON = "Based on {company} ({ticker}), {years}"
PART_ANSWER = "Answer"
PART_FIGURES = "Figures"
PART_QUOTES = "What the company says"
PART_GAPS = "Not found in the reports"
EMPTY_ANSWER = "No statement in this answer."
EMPTY_FIGURES = "No figures in this answer."
EMPTY_QUOTES = "No quotes in this answer."
EMPTY_GAPS = "Nothing is missing."
COL_FIGURE = "Figure"
COL_YEAR = "Fiscal year"
COL_VALUE = "Value"
COL_UNIT = "Unit"
COL_SOURCE = "Source"
COL_NOTE = "Note"
NOTE_QUOTED = "quoted from the report"
NOTE_BASED_ON_QUOTED = "based on a quoted figure"
NOTE_FROM_REPORT = "from the {label} report"
CELL_NOT_IN_ANSWER = "Not in this answer"
COMPARISON_TITLE = "Comparison by year"
COL_ASPECT = "Aspect"
COL_STATUS = "Status"
STATUS_CHANGED = "Changed"
STATUS_SAME = "Same"
STATUS_SOME = "Only in some years"
STATUS_INCOMPLETE = "Incomplete"
CELL_NOTHING = "Nothing found for this year."
SCOPE_OUTSIDE = "Outside the selected reports"
SCOPE_OTHER_COMPANY = "About another company"
SUGGESTIONS = "You could ask:"
QUOTE = '"{text}"'
QUOTE_WITH_YEAR = '{year}: "{text}"'
CITE = "{number}"
CITE_WITH_YEAR = "{number} - {year}"
CITE_HELP = "{kind}, {year}, {where}"
CITE_HELP_SHORT = "{kind}, {where}"
CITE_UNKNOWN = "The details of this source are not available."
SOURCES_INCOMPLETE = "Some source details of this answer could not be prepared."
NOTE_SELECTION_CHANGED = (
    "The selection changed to {company} ({ticker}), {years}. The next answer starts a new "
    "conversation and does not use the earlier turns."
)
NOTE_SELECTION_EMPTY = "No report is selected now. Tick at least one fiscal year to go on."
NOTE_NEW_CONVERSATION = (
    "The backend started a new conversation. Earlier turns are not used for the next answers."
)
STOP = "Stop"
STOP_HELP = "Stop this question"

# --- Errors ---------------------------------------------------------------------------------

ERROR_TITLE = "ReportTrace could not answer this question."
ERROR_STEPS = "Steps completed before the error:"
BACKEND_DOWN = (
    'The ReportTrace backend cannot be reached. Start it with "uv run reporttrace", then '
    "click Retry."
)
BAD_RESPONSE = "The backend sent an answer that ReportTrace cannot read."
STREAM_BROKEN = (
    "The connection to the backend was lost before the answer arrived. No answer is shown."
)
LIBRARY_PROBLEM = "The report library is not ready."
REQUEST_FAILED = "This could not be loaded: {message}"
STOPPED = "You stopped this question. No answer is shown."

YEARS_JOIN = ", "
