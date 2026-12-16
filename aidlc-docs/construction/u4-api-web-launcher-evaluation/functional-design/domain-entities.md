# Domain Entities: U4 API, Web Page, Launcher, and Evaluation

This document defines the data that U4 adds: the schemas of the API and of the stream, the data of the Evidence Cards, the session state of the page, the types of the evaluation, and the configuration of the runtime and of the launcher. The code blocks are design notation, not product code. Rules are named as in `business-rules.md`; tests as in `business-logic-model.md` Section 11.

U4 adds no entity to `domain.py` and changes none.

## 1. Existing Types Used by U4

| Type or name | From | How U4 uses it | Guard |
| --- | --- | --- | --- |
| `TICKER_PATTERN`, `EVIDENCE_ID_PATTERN`, `FIGURE_ID_PATTERN`, `CALCULATION_ID_PATTERN`, `MIN_FISCAL_YEAR`, `MAX_FISCAL_YEAR`, `MAX_SELECTED_YEARS` | U0 `domain.py` | The schemas import them; no pattern or limit is written a second time | UT-A-03, UT-A-02 |
| `Selection`, `QuestionRequest` | U0 | The API builds them from a valid `AskRequest` and gives the request to `QuestionService.ask` | IT-A-06 |
| `StepEvent`, `AnswerEvent`, `ErrorEvent`, `Step`, `StepKind`, `CheckedAnswer`, `AnswerSentence`, `FigureRow`, `QuoteItem`, `ComparisonRow`, `GapItem` | U0 | Read only. Each has a schema with the same field names (Section 3) | UT-A-05, UT-A-04 |
| `Company`, `FiscalYear`, `Filing`, `Passage`, `Figure`, `Calculation` | U0 | Read only, from the stores and from the evidence record | IT-A-04, IT-A-20, IT-A-23, UT-A-52 |
| `Settings`, `load_settings`, `SettingsError` | U0 `settings.py` | The backend, the evaluation, and the launcher load them. The page does not (BR-U4-99) | UT-A-58, UT-P-15 |
| `open_library`, `LibraryNotFoundError`, `CompanyStore`, `PassageStore`, `FigureStore`, `LibraryInfoStore`, `PassageIndex` | U1 `storage` | `build_runtime` opens the library read-only and builds the stores; U4 calls only their read methods | UT-A-56, IT-A-30 |
| `normalise_quote`, `quote_in_passage`, `figure_quoted_in_passage` | U2 `agent/checking.py` | The position of a quote (BR-U4-45); the check that a quoted value stands in its passage as a whole number (BR-U4-48) | UT-A-18, UT-A-07 |
| `find_numbers`, `ShownNumber` | U2 `tools/numbers.py` | The number of a quoted figure, read as the table guard reads it | UT-A-07 |
| `id_kind`, `EvidenceRecord` (read methods) | U2 `agent/context.py` | The kind of a cited ID; the calculations and passages of a conversation | UT-A-06, UT-A-07 |
| `QuestionService` (`agent/service.py`), `ConversationRegistry`, `Conversation.evidence` (`agent/conversations.py`), `new_checkpointer` (`agent/factory.py`), `RunLogWriter` (`agent/run_log.py`) | U3 | One service for the process; the registry is built by U4 and given to the service (UC-9) | UT-A-56, UT-A-06 |
| `build_chat_model`, `build_embeddings`, `embedding_model_name` | U3 `agent/models.py` | The only place where models are built (NFR-6.3) | UT-A-56 |
| `table_rows`, `TableRow`, `cells_with`, `names`, `content_words` | U3 `agent/tables.py` | The row and the cell of a quoted or filed figure (BR-U4-47, BR-U4-49) | UT-A-07, UT-A-30 |

U4 uses no private name (a name that starts with an underscore) of another unit.

## 2. API Request and Response Schemas

All schemas are Pydantic models in `reporttrace/api/schemas.py`. The page imports the same module, so both sides read one definition. A request model refuses unknown fields. Dates are ISO dates. A `Decimal` is sent as a string and is never turned into a float.

### 2.1 Shared Types

```python
Ticker = Annotated[str, StringConstraints(pattern=TICKER_PATTERN)]
EvidenceId = Annotated[str, StringConstraints(pattern=EVIDENCE_ID_PATTERN)]
FigureId = Annotated[str, StringConstraints(pattern=FIGURE_ID_PATTERN)]
ConversationId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
FiscalYearNumber = Annotated[int, Field(ge=MIN_FISCAL_YEAR, le=MAX_FISCAL_YEAR)]

class Span(BaseModel):
    """Characters of the stored text of one passage: 0 <= start < end <= len(text)."""
    start: int
    end: int

class ErrorBody(BaseModel):
    code: str
    message: str

class ErrorResponse(BaseModel):
    error: ErrorBody
```

### 2.2 Health and Library

```python
class ProblemSchema(BaseModel):
    code: Literal["LIBRARY_MISSING", "LIBRARY_EMPTY", "INDEX_MISSING", "EMBEDDING_MODEL_MISMATCH"]
    message: str
    recovery: str

class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    library_loaded: bool
    index_ready: bool
    embedding_model_matches: bool
    questions_enabled: bool
    companies: int
    reports: int
    library_built_at: str | None             # as the library stores it
    library_embedding_model: str | None
    configured_embedding_model: str
    problems: list[ProblemSchema]

class FiscalYearSchema(BaseModel):
    fiscal_year: int
    label: str                               # the label of the company (FR-1.7)
    period_end: date

class CompanySchema(BaseModel):
    ticker: str
    name: str
    fiscal_years: list[FiscalYearSchema]     # newest first

class CompaniesResponse(BaseModel):
    companies: list[CompanySchema]           # sorted by name
```

### 2.3 Questions and Conversations

```python
class AskRequest(BaseModel):
    question: str                            # stripped; 1 to 1,000 characters
    ticker: Ticker
    fiscal_years: list[FiscalYearNumber]     # 1 to 3, all different; kept in ascending order
    conversation_id: ConversationId | None = None
```

`POST /api/questions` answers with the stream of Section 3. `DELETE /api/conversations/{conversation_id}` has no body and answers 204.

### 2.4 Evidence and Figures

```python
class EvidenceResponse(BaseModel):
    evidence_id: str
    ticker: str
    company_name: str
    fiscal_year: int
    fiscal_year_label: str | None
    period_end: date | None
    section: str                             # the section label, for example an item or a note
    section_title: str | None
    position: int
    text: str                                # the stored text, unchanged
    filing_url: str

class PassageBrief(BaseModel):
    evidence_id: str
    section: str
    position: int
    text: str

class EvidenceContextResponse(BaseModel):
    evidence_id: str
    before: PassageBrief | None
    after: PassageBrief | None

class FigureResponse(BaseModel):
    figure_id: str
    ticker: str
    company_name: str
    line_item: str
    line_item_label: str                     # the name of the line item, from the library
    filed_label: str
    fiscal_year: int
    fiscal_year_label: str | None            # None when the library has no report of that year
    period_start: date | None
    period_end: date
    value: str                               # the filed Decimal in plain notation
    value_text: str                          # the same digits grouped with commas; no rounding
    unit: str
    source_fiscal_year: int                  # the report that filed the value (FR-6.2)
    source_report_label: str | None
    filing_url: str
```

`fiscal_year_label` and `source_report_label` come from the library. When the library has no report of a fiscal year (an earlier year that a later report filed), the label is `None` and the page writes the number of the year with a general word ("fiscal year 2023"); it never makes up the label of the company.

### 2.5 Reports and Documents (DC-1)

```python
class SectionSchema(BaseModel):
    index: int                               # 1, 2, 3 in the order of the library; the anchor is "s-<index>"
    section: str
    title: str
    first_evidence_id: str
    passage_count: int

class ReportResponse(BaseModel):
    ticker: str
    company_name: str
    fiscal_year: int
    fiscal_year_label: str
    period_end: date
    filed_on: date
    accession_number: str
    filing_url: str
    form: Literal["10-K"]
    passage_count: int
    sections: list[SectionSchema]
```

`GET /api/reports/{ticker}/{fiscal_year}/document` answers with `text/html; charset=utf-8`, not with JSON. Its query parameters:

| Parameter | Type and range | Meaning | P |
| --- | --- | --- | --- |
| `evidence_id` | `EvidenceId`; a passage of this report | The passage to frame. Needed for `mark`, `row`, and `cell` | 1 |
| `mark` | `start-end`, two whole numbers inside the text of the passage | The words of a quote, or the characters of a value | 1 |
| `row` | `start-end` inside the text of the passage | The table row | 1 |
| `cell` | `start-end` inside `row` | The cell of the row | 1 |
| `n` | 0 to 999,999 | A counter. The backend does not use it; a new value makes the browser load the frame again, so that a second click on the same citation moves the view again | 1 |
| `find` | 2 to 100 characters | Words to mark in every passage | 2 |
| `zoom` | 90, 100, 110, 125, or 150 | Size of the text in percent | 2 |
| `width` | `page` or `fit` | The width of the reading column | 2 |

The fragment of the address (`#p-<evidence ID>` or `#s-<index>`) is read by the browser only.

```python
class SearchHit(BaseModel):                  # priority 2
    evidence_id: str
    section: str
    section_title: str | None
    span: Span                               # the hit in the text of the passage
    snippet: str                             # up to 160 characters of the stored text around the hit
    snippet_span: Span                       # the hit inside the snippet

class SearchResponse(BaseModel):             # priority 2
    query: str
    hits: list[SearchHit]                    # at most 50, in the order of the report
    truncated: bool

class FigureLocationResponse(BaseModel):     # priority 2
    figure_id: str
    located: bool
    ticker: str | None                       # the report that holds the row
    fiscal_year: int | None
    evidence_id: str | None
    row: Span | None
    cell: Span | None
    places: int                              # how many rows passed every check; 0 when not located
```

## 3. Stream Event Schemas

One JSON object on each line of `POST /api/questions`. The field `type` tells the three kinds apart.

```python
class SelectionSchema(BaseModel):
    ticker: str
    fiscal_years: list[int]

class StepSchema(BaseModel):
    index: int
    kind: str                                # the value of StepKind; a string, so that a new kind does not break the page
    description: str
    fiscal_year: int | None
    elapsed_ms: int

class AnswerSentenceSchema(BaseModel):
    text: str
    citations: list[str]
    topic: str

class FigureRowSchema(BaseModel):
    label: str
    fiscal_year: int
    display_value: str
    unit: str
    source_id: str
    formula: str | None
    quoted: bool
    based_on_quoted: bool
    source_report: int | None

class QuoteItemSchema(BaseModel):
    text: str
    evidence_id: str
    fiscal_year: int
    topic: str

class ComparisonRowSchema(BaseModel):
    aspect: str
    status: str                              # changed, same, only_some_years, incomplete
    cells: dict[int, list[AnswerSentenceSchema]]

class GapItemSchema(BaseModel):
    text: str

class CheckedAnswerSchema(BaseModel):
    sentences: list[AnswerSentenceSchema]
    figures: list[FigureRowSchema]
    quotes: list[QuoteItemSchema]
    comparison: list[ComparisonRowSchema]
    gaps: list[GapItemSchema]
    notes: list[str]
    scope: str                               # answered, outside_reports, other_company
    suggestions: list[str]

class StepEventSchema(BaseModel):
    type: Literal["step"]
    conversation_id: str
    step: StepSchema

class AnswerEventSchema(BaseModel):
    type: Literal["answer"]
    conversation_id: str
    selection: SelectionSchema
    answer: CheckedAnswerSchema
    steps: list[StepSchema]
    limit_reached: bool
    sources: AnswerSources                   # Section 4; the one addition of U4

class ErrorEventSchema(BaseModel):
    type: Literal["error"]
    conversation_id: str | None
    code: str
    message: str
    steps: list[StepSchema]

QuestionEventSchema = Annotated[
    StepEventSchema | AnswerEventSchema | ErrorEventSchema, Field(discriminator="type")
]
```

| Entity of `domain.py` | Schema | Difference |
| --- | --- | --- |
| `StepEvent` | `StepEventSchema` | `type` added |
| `AnswerEvent` | `AnswerEventSchema` | `type` and `sources` added |
| `ErrorEvent` | `ErrorEventSchema` | `type` added |
| `Step` | `StepSchema` | `kind` is the text value of `StepKind` |
| `Selection` | `SelectionSchema` | `fiscal_years` is a list (JSON has no tuple) |
| `CheckedAnswer` and its parts | The schemas of the same name | None. In JSON the keys of `cells` are the years as text; Pydantic reads them back as numbers |

The contract test UT-A-05 compares the field names of each pair, so a field that U0 adds or renames later fails a test of U4 instead of being dropped without notice (BR-U4-23).

## 4. Evidence Card Data Structures

`sources` gives the page what it needs to open a card and to mark a place without a second question to the model (BR-U4-24). The full text of a passage and the facts of a figure are not in it; the page asks the evidence and figure endpoints for them when a card opens.

```python
class SourceItem(BaseModel):
    id: str
    kind: Literal["passage", "figure", "calculation"]   # from id_kind
    found: bool                              # False when the library or the record does not hold the ID
    ticker: str | None
    fiscal_year: int | None                  # passage: year of its report; figure: year of the value; calculation: its year or None
    report_year: int | None                  # the report to open: passage year; source year of a figure; None for a calculation
    section: str | None                      # passage only
    section_title: str | None
    label: str | None                        # figure: filed label; calculation: operation
    unit: str | None

class QuoteMark(BaseModel):                  # one for each item of answer.quotes, in the same order
    found: bool
    span: Span | None

class FigureMark(BaseModel):                 # one for each row of answer.figures, in the same order
    level: Literal["cell", "row", "value", "passage", "none"]
    row: Span | None
    cell: Span | None                        # level cell: the cell; level value: the characters of the value
    column_year: int | None                  # the fiscal year that the heading confirms

class OperandSource(BaseModel):
    value: str                               # the Decimal as recorded, plain notation
    value_text: str                          # the same digits grouped with commas; no rounding
    source_id: str                           # a figure ID, a calculation ID, or an evidence ID

class CalculationSource(BaseModel):
    calculation_id: str
    operation: str
    formula: str
    result: str                              # the recorded Decimal, plain notation
    unit: str | None
    fiscal_year: int | None
    based_on_quoted: bool
    operands: list[OperandSource]

class AnswerSources(BaseModel):
    complete: bool                           # False when a part could not be built
    items: dict[str, SourceItem]             # every ID cited in the answer and every operand of a cited calculation
    quote_marks: list[QuoteMark]
    figure_marks: list[FigureMark]
    calculations: dict[str, CalculationSource]
```

| `FigureMark.level` | When | Rule |
| --- | --- | --- |
| `cell` | Exactly one cell passes the checks, and its number stands once in the line of its row | BR-U4-47 |
| `row` | Exactly one cell passes the checks, and its number stands more than once in the line | BR-U4-47 |
| `value` | The checks do not give one cell, and the value stands exactly once in the passage as a whole number | BR-U4-48 |
| `passage` | The row is a quoted figure and nothing inside the passage can be marked | BR-U4-48 |
| `none` | The row is a filed figure or a calculation | BR-U4-50 |

What the page holds for the open card:

```python
@dataclass(frozen=True)
class CardRef:
    kind: Literal["passage", "figure", "calculation"]
    source_id: str
    turn: int                                # the turn the citation belongs to
    quote: int | None                        # index in answer.quotes, when the citation is a quote
    figure_row: int | None                   # index in answer.figures, when the citation is a figure row
```

The card is drawn from the `CardRef`, the `sources` of its turn, and the answer of the evidence or figure endpoint. Nothing of a card is kept between two openings except the `CardRef`.

## 5. Front-End Session State

Everything is kept in `st.session_state` of the browser session, under the keys below. Nothing is written to disk by the page. A reload of the browser page starts a new session, as FR-3.4 allows for turns that are kept in memory only.

| Key | Type | Meaning | Changed by |
| --- | --- | --- | --- |
| `selected_ticker` | `str \| None` | The company of the Selected Reports | A tick in the library |
| `selected_years` | `tuple[int, ...]` | The ticked years, ascending, 0 to 3 | A tick in the library |
| `active_document` | `DocumentRef \| None` | The report that the viewer shows | Report name, year tab, citation, Back, first tick |
| `viewer_target` | `ViewerTarget \| None` | The place and the marks in the document | Citation, section, search hit, Back |
| `viewer_history` | `list[ViewerPlace]` | The places before, at most 20 | Citation (push), Back (pop) |
| `viewer_counter` | `int` | The value of `n` of the document address | Every citation click |
| `viewer_url` | `str \| None` | The address that was given to the frame in this run; kept so that page tests can read it | Every run that draws the frame |
| `card` | `CardRef \| None` | The open Evidence Card | Citation, operand, Close |
| `card_context` | `bool` | The neighbours of the passage are shown | "Show context" |
| `conversation_id` | `str \| None` | The ID of the last final line | Final line; cleared by Clear and by a change of the selection |
| `turns` | `list[Turn \| Note]` | The chat on the page | Final line, note, Clear |
| `pending_question` | `str \| None` | A question that is being sent | Send; cleared by the final line |
| `busy` | `bool` | A question is running | Send; final line or failure |
| `library_query` | `str` | The text of the search box of the library | The search box |
| `view_wide` | `bool` | The viewer is enlarged (priority 2) | Enlarge |
| `message` | `str \| None` | One message of the last action, for example a refused fourth tick | Any action |

```python
@dataclass(frozen=True)
class DocumentRef:
    ticker: str
    fiscal_year: int

@dataclass(frozen=True)
class ViewerTarget:
    evidence_id: str | None                  # None: the top of the document or a section
    section_index: int | None
    mark: Span | None
    row: Span | None
    cell: Span | None

@dataclass(frozen=True)
class ViewerPlace:
    document: DocumentRef | None
    target: ViewerTarget | None
    card: CardRef | None

@dataclass(frozen=True)
class Turn:
    question: str
    selection: SelectionSchema | None        # from the final line; None for a failure before any line
    conversation_id: str | None
    steps: list[StepSchema]
    answer: CheckedAnswerSchema | None       # None when the question ended with an error
    sources: AnswerSources | None
    limit_reached: bool
    error: ErrorBody | None
    stopped: bool                            # priority 2: ended by the Stop control

@dataclass(frozen=True)
class Note:
    kind: Literal["selection_changed", "new_conversation"]
    text: str
```

The transitions are pure functions of `ui/state.py`: they take the state and an event and return the new state, without Streamlit. This is what the tests of family UT-P check (UT-P-01 to UT-P-12).

## 6. Evaluation Data Structures

```python
class ExpectedFigure(BaseModel):
    label: str
    fiscal_year: int
    value: Decimal                           # written as a string in the file
    unit: str
    given_as: Literal["filed", "calculated", "quoted"]

class EvalQuestion(BaseModel):
    question_id: str                         # unique in the set
    kind: Literal["text", "figure", "comparison", "unanswerable"]
    ticker: Ticker
    fiscal_years: list[FiscalYearNumber]     # 1 to 3, as a selection
    question: str                            # 1 to 1,000 characters
    follows: str | None = None               # the question whose conversation this one continues
    expected_figures: list[ExpectedFigure] = []
    expected_sections: list[str] = []        # an item, or an item and a note (FR-11.6)
    reference_answer: str = ""
    tags: list[str] = []                     # for example a regression scenario
    author: str                              # the member who wrote the question
    checked_by: str | None = None            # another member, who checked it against the filing
    checked_on: date | None = None

class EvalSet(BaseModel):
    version: int
    test_data: bool = False                  # True marks a fixture: every output says so
    questions: list[EvalQuestion]

@dataclass(frozen=True)
class EvalResult:
    question_id: str
    status: Literal["answered", "error", "not_run"]
    reason: str                              # for not_run: why
    answer: CheckedAnswer | None
    error: ErrorEvent | None
    conversation_id: str | None
    retrieved_sections: list[str]            # the sections of every passage of the evidence record
    quotes_checked: int
    quotes_matching: int
    seconds: float | None                    # from the call of ask to the final event
    steps: int

class Rating(BaseModel):
    question_id: str
    rater: str
    rating: Literal["correct", "partly", "wrong"]
    comment: str = ""

@dataclass(frozen=True)
class MetricValue:
    name: str
    value: Decimal | None                    # None means "not available"
    target: str
    state: Literal["met", "missed", "not available"]
    counted: int                             # the size of the denominator
    reason: str                              # for "not available": what is missing

@dataclass(frozen=True)
class MissedQuestion:
    question_id: str
    metric: str
    facts: str                               # what the script knows: error code, missing figure, no passage from the expected section, seconds

@dataclass(frozen=True)
class MetricSummary:
    metrics: list[MetricValue]
    missed: list[MissedQuestion]             # question ID, metric, and the facts the script knows
    not_run: list[tuple[str, str]]           # question ID and reason
    disputed: list[str]
    complete: bool                           # False puts the banner on the report
```

`EvalQuestion`, `EvalResult`, `ExpectedFigure`, `Rating`, and `MetricSummary` keep the names of `component-methods.md`. The validators of the loader are listed in `business-logic-model.md` Section 7.1.

Files of the evaluation:

| File | Where | Written by | In Git |
| --- | --- | --- | --- |
| `questions.json` | `evaluation/` at the root of the repository | The members of the team | Yes |
| `fixture_questions.json` (`test_data` true) | `tests/fixtures/evaluation/` | The Code Generation stage, as test data | Yes |
| `results.jsonl`, `run.json` | The folder of the run under `evaluation/` in the data folder | `reporttrace-eval run` | No (the data folder is ignored) |
| `ratings_rater1.csv`, `ratings_rater2.csv` | The folder of the run | Written empty by `run`; filled in by one member each | No |
| `adjudication.csv` | The folder of the run | Written by `report` with the questions on which the two ratings differ; filled in by the two members together | No |
| `report.md` | The folder of the run | `reporttrace-eval report` | No; a member copies the final report into the documentation when the evaluation is complete |

## 7. Runtime and Launcher Configuration

```python
@dataclass(frozen=True)
class RuntimeProblem:
    code: str                                # one of the four codes of business-rules.md Section 2.1
    message: str
    recovery: str

@dataclass
class Runtime:
    settings: Settings
    companies: CompanyStore | None           # None only for LIBRARY_MISSING
    passages: PassageStore | None
    figures: FigureStore | None
    library_info: LibraryInfoStore | None
    registry: ConversationRegistry | None    # None while questions are not accepted
    service: QuestionService | None
    problems: tuple[RuntimeProblem, ...]

    @property
    def library_ready(self) -> bool: ...     # the reading endpoints can work
    @property
    def questions_ready(self) -> bool: ...   # no problem at all
    def close(self) -> None: ...             # closes the connection of the library

def build_runtime(settings: Settings, *, chat_model: BaseChatModel | None = None,
                  embeddings: Embeddings | None = None) -> Runtime: ...

def create_app(settings: Settings | None = None, runtime: Runtime | None = None) -> FastAPI: ...
```

The two keyword arguments of `build_runtime` exist for tests, which pass the scripted model and the fake embeddings; production passes none and the models come from `agent/models.py`.

| Setting | Source | Used by | Note |
| --- | --- | --- | --- |
| `Settings` (all fields) | `.env` and the environment, through `load_settings` of U0 | Backend, evaluation, launcher | U4 adds no field to `Settings` |
| `DATA_DIR`, `EMBEDDING_BACKEND`, `EMBEDDING_MODEL` | As above | `build_runtime` | Selecting another library needs only these (Q15) |
| `BACKEND_HOST`, `BACKEND_PORT`, `PAGE_PORT` | As above | Launcher; the header `frame-ancestors` of the document | Defaults `127.0.0.1`, 8000, 8501 |
| `REPORTTRACE_BACKEND_URL` | Set by the launcher for the page process | `ui/client.py` | Default `http://127.0.0.1:8000`; must be on this laptop (BR-U4-101) |
| `REPORTTRACE_VIEWER_MODE` | The environment of the page; passed on by the launcher when it is set | `ui/app.py` | `frame` (default) or `text` (BR-U4-98) |

Constants of the launcher (in `launcher.py`, not settings): the wait for the health check is 60 seconds with one request every 0.5 seconds; the wait before a process is ended by force is 5 seconds; the exit codes are 0, 1, and 2 (BR-U4-118).

## 8. Differences From the Approved Application Design

The approved text of `components.md`, `component-methods.md`, and `services.md` is kept; dated notes in those documents point here. Each difference is covered by DC-1, DC-2, or UC-9, or follows from the code of U0 to U3 as built.

| # | Approved design | This design | Why | Covered by |
| --- | --- | --- | --- | --- |
| 1 | `create_app() -> FastAPI` | `create_app(settings=None, runtime=None)` | Tests and the evaluation pass a runtime built on a test library; production passes nothing | DC-2 |
| 2 | Dependencies `get_company_store`, `get_passage_store`, `get_figure_store`, `get_question_service` | One dependency `get_runtime`, and `require_library` and `require_questions`, which answer `LIBRARY_NOT_READY` | The backend can start without a library (Q10) | DC-1 |
| 3 | Seven endpoints | Eleven: also `GET /api/reports/{ticker}/{fiscal_year}`, `.../document`, `.../search`, and `GET /api/figures/{figure_id}/location` | The Document Viewer and evidence linking (RC-4) | DC-1 |
| 4 | `HealthResponse`: library loaded, embedding model matches | Also `status`, `index_ready`, `questions_enabled`, counts, the date, the two model names, and `problems` | The page must explain the reason and the way to recover (Q10) | DC-1 |
| 5 | `GET /api/companies`: no error | `LIBRARY_NOT_READY` when there is no library | As 2 | DC-1 |
| 6 | `EvidenceResponse`, `FigureResponse` as in FR-7.2 and FR-7.4 | Also the name of the company, the labels of the years, the title of the section, the name of the line item, `value_text` | The card shows them without a second request | DC-1 |
| 7 | The answer line is the `AnswerEvent` | Also `sources` | The kind of each citation, the marks, the calculations (Section 4) | DC-1, UC-9 |
| 8 | Error codes named in the table: `TICKER_NOT_FOUND`, `EVIDENCE_NOT_FOUND`, `FIGURE_NOT_FOUND`, and the validation shape | Also `YEAR_NOT_AVAILABLE`, `LIBRARY_NOT_READY`, `NOT_FOUND`, `METHOD_NOT_ALLOWED`, `INTERNAL_ERROR` | One shape for every answer that is not a success (NFR-5.1) | DC-1 |
| 9 | `BackendClient` with seven methods; `BackendUnavailable` | Also `get_report`, `document_url`, `search_report`, `get_figure_location`, and `BackendError` for an error answer | As 3; the page shows the message of the backend in place | DC-1 |
| 10 | The page builds its client from `Settings` (C12 requires C2) | The page reads `REPORTTRACE_BACKEND_URL` and does not import `settings` | No secret in the page process | DC-2 |
| 11 | `ui/`: `app.py`, `client.py`, `views.py` | Also `state.py`, `texts.py`, `theme.py` | State transitions can be tested without Streamlit; one place for the English texts | DC-2 |
| 12 | Views `render_selection_panel`, `render_selection_note`, `render_steps`, `render_answer`, `render_evidence_card`, `render_figure_card` | The components of `frontend-components.md` Section 3; a viewer and a calculation card are added | RC-4 | DC-1 |
| 13 | `api/`: `app.py`, `errors.py`, `dependencies.py`, `schemas.py`, four routers | Also `sources.py`, `locating.py`, `reports.py`, `document.py` | The new endpoints and the marks | DC-1 |
| 14 | `EvaluationRunner(service, passages)` | `EvaluationRunner(service, registry, passages, figures)` | The retrieved passages come from the evidence record; a filed figure is compared by its stored value | DC-2, UC-9 |
| 15 | `EvalQuestion` with seven fields | Also `follows`, `reference_answer`, `tags`, `author`, `checked_by`, `checked_on`; `EvalSet` with `test_data` | FR-11.3 must be checkable; follow-up questions; fixtures must be marked | DC-2 |
| 16 | `EvalResult` with seven fields | Also `status`, `reason`, `conversation_id`, `steps`; `seconds` can be `None` | "Not run" must be a state of its own (Q15) | DC-2 |
| 17 | Metric functions return `float` | They return `MetricValue`, whose value is a `Decimal` or `None` | "Not available" must not look like a number | DC-2 |
| 18 | `write_rating_sheet(results, questions, path)`: one sheet | Two sheets and one adjudication sheet | Two raters who do not see each other's rating (Q13) | DC-2 |
| 19 | `reporttrace-eval`: `run` and `report` | Also `check` (validates the set and prints its counts; no model call) and the flag `--confirm-real-model` for `run` | No paid call without an explicit decision | DC-2 |
| 20 | No shared builder | `reporttrace/runtime.py` with `build_runtime` | The API and the evaluation must build the same service | DC-2 |
| 21 | `launcher.main()`: start both processes, stop both on Ctrl+C | Also: check the settings and the ports first; wait for the health check; pass the backend address to the page and remove the secrets from its environment | NFR-3.2; a clear message instead of a half-started product | DC-2 |
| 22 | U3 design: U4 calls `ask` and `clear` only | U4 also builds the registry and reads the evidence record after the final event | Calculation card; retrieval metric | UC-9 |
| 23 | `component-methods.md` names the defaults `gpt-4o` and `text-embedding-3-small`, and `open_library` under `reporttrace.storage` | U4 uses the code as built: the defaults of `settings.py`, and `open_library` from `reporttrace.storage.database` | The code of U0 and U1 is the baseline | Code as built |
| 24 | Tests: `tests/unit/api/`, `tests/unit/evaluation/`, `tests/unit/test_launcher.py`, `tests/integration/test_api.py`, `tests/integration/test_evaluation_runner.py`, `tests/ui/test_page_smoke.py` | The same places, with more files, and also `tests/unit/ui/`, `tests/unit/test_runtime.py`, `tests/fixtures/evaluation/`, and tests of U4 in `tests/acceptance/` | The page state and the client are tested without a browser | DC-2 |

Not changed: the seven approved endpoints keep their paths and methods; the media type of the stream; the three entry points of `pyproject.toml`; `tech-env.md`; every interface of U0 to U3.

## 9. Routine Details Decided in the Design

The owner left routine details to the design. These are the ones a reviewer may want to see. None changes an approved interface of U0 to U3, adds a dependency, or changes `tech-env.md`. Any of them can be changed at the review of this design.

| # | Detail | Decision | Reason |
| --- | --- | --- | --- |
| 1 | Pattern of a conversation ID in a request | `^[A-Za-z0-9_-]{1,64}$` | U3 makes the IDs (32 hexadecimal characters today). U4 must not depend on that form, and it must still refuse text that could be misused in a path or a log |
| 2 | HTTP status of each code | 422 validation; 404 for every "not found"; 503 library not ready; 500 internal; 405 wrong method | One status for one code makes the client simple |
| 3 | A question is refused before the stream; an error of the service comes inside the stream | Status 4xx or 503 with the error shape before; status 200 with a final error line after | Once the first line is sent the status cannot change; U3 gives its errors as events |
| 4 | A sources failure | The checked answer is still sent, with `complete` false | The answer passed the check; a missing mark must not hide it |
| 5 | Decimals in JSON | Strings in plain notation (`format(value, "f")`), and a second string grouped with commas | No float, no rounding, no exponent; the page shows the string |
| 6 | The form of a report | The fixed text "Form 10-K" | The library holds only Form 10-K filings (FR-1.1); `Filing` has no field for the form |
| 7 | Composing a report | `list_section_titles`, then `list_section` for each section; kept in memory, at most 8 reports | Uses only read methods that exist; a report is at most about 375,000 characters in the local library |
| 8 | The style of a passage in the document | `white-space: pre-wrap`, so that line breaks and runs of spaces are shown as stored | "Every character as stored" is then true for the page that the user sees, and tables keep their lines |
| 9 | The link to sec.gov | In the toolbar and on the card (Streamlit elements), not inside the document | The document then holds no link at all, which keeps its policy simple |
| 10 | A second click on the same citation | The counter `n` in the address | A browser does not scroll again when the address is the same |
| 11 | Position of a quote | The comparison form is built by calling `normalise_quote` on each character of the stored text, so that each character of the comparison form knows the character it came from | The private character table of U2 is not copied; the contract test proves the result equals `normalise_quote` of the whole text |
| 12 | The year of a table column | The rule of the table guard of U3, written again with the public fields `TableRow.years` and `Passage.fiscal_year`: the heading counts only when its newest year is the fiscal year of the report | The function of U3 is private. Using the same rule means the viewer never confirms a column that the answer check would not accept |
| 13 | The scale of a table for a filed figure (priority 2) | U4 reads the words "in thousands", "in millions", "in billions" from `TableRow.scale` and from the label of the row with its own small reader | The reader of U3 is private; the rule needs exactly one of three words and nothing else |
| 14 | Mapping a row to its characters | The lines of the stored text are compared with `TableRow.line` after the same white-space rule that `table_rows` uses; a row whose label stands on the line before covers both lines | Checked on the local library: every one of 2,862 rows is found again |
| 15 | The value of a filed figure on the card | `value_text`: the filed digits grouped with commas, with the unit | The value "as filed" (FR-7.4). The rounded form stays where U2 made it, in the answer |
| 16 | Citations in the chat | Small buttons after the sentence, row, or quote, numbered in the turn | A link inside a sentence would need markup of the page; a button works with plain Streamlit and can be tested |
| 17 | Where the evidence card is | One expander, open, at the top of the viewer (Q6) | `tech-env.md` names `st.expander` for cards |
| 18 | The first tick opens the report | Only when no document is open | The viewer is not empty after the first step, and a later tick never takes the reader away from a place |
| 19 | History of the viewer | At most 20 places | Enough to follow a calculation through its inputs |
| 20 | Clearing on a change of the selection | The page calls `DELETE` for the old conversation; a failure of this call is ignored | U3 would start a new conversation for another selection in any case; the call only frees memory earlier |
| 21 | Names of months | A fixed English list in `ui/texts.py` | The laptop of this project runs a Chinese Windows; dates must still be English (NFR-8.1) |
| 22 | Drawing text | Text of an answer, a step, or a passage is escaped for Markdown, LaTeX, and HTML | A dollar sign in financial text would otherwise start a formula in Streamlit |
| 23 | Page tests | `AppTest` with `BackendClient(http=TestClient(app))`: the page and the real API run in one process | The tests also prove that the page and the API agree; no network, no server |
| 24 | The real-model run | The flag `--confirm-real-model`; the number of model requests is computed from the limits of U3, with the formula fixed in the Code Generation plan | No paid call by accident |
| 25 | Time limits of the client | 5 seconds to connect; 30 seconds for a short request; 300 seconds between two lines of a stream | NFR-1.2 allows three tries of 60 seconds for one model call |
| 26 | The fallback of the viewer | `REPORTTRACE_VIEWER_MODE=text` | The frame is the one part that only a real browser can prove (MV-2); the evidence must not depend on it |
| 27 | Folder of a run of the evaluation | A folder named by the UTC time of the run under `evaluation/` in the data folder | The data folder is ignored by Git; two runs never overwrite each other |
| 28 | What is not designed | The priority-3 ideas of the plan (Section 5.7) and the original-layout view C2 (FR-12.11) | They are considered only after every Must item is finished and tested (Q3, Q16) |

## 10. Relationships

- One `Runtime` holds one `QuestionService` and one `ConversationRegistry`; the API and the evaluation each build one.
- One conversation (U3) has one evidence record; one question gives one final line; one answer line has one `AnswerSources`.
- One `Turn` of the page belongs to one final line and keeps its own `sources`, so that its citations work after the selection or the conversation changed.
- One `CardRef` points to one cited ID of one turn. One `ViewerTarget` points to at most one passage of one report.
- The Selected Reports (`selected_ticker`, `selected_years`) and the Active Document (`active_document`) have no reference to each other.
- One `EvalQuestion` gives one `EvalResult`; an answered result gets two `Rating` rows, and a third one when the two differ.
