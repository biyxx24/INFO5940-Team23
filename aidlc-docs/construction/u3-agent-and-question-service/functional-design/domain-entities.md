# Domain Entities: U3 Agent and Question Service

U3 adds no stored data. Its entities live in memory for the life of the backend, except the run log, which is a file.

## 1. Existing Types Used by U3

| Type | Unit | Use in U3 |
| --- | --- | --- |
| `Selection`, `QuestionRequest` | U0 | Input of `ask`; `Selection` decides whether a conversation continues |
| `Step`, `StepKind`, `StepEvent`, `AnswerEvent`, `ErrorEvent`, `QuestionEvent` | U0 | The events that `ask` yields |
| `CheckedAnswer`, `CheckResult`, `CheckFailure`, `RemovedItem` | U0 | Results of the answer check |
| `RunRecord`, `ToolCallRecord`, `TokenUsage` | U0 | The run log (extended by UC-4, Section 2) |
| `Settings`, `build_chat_model` | U0 | The model name and the strings to redact; the chat model |
| `CompanyStore`, `FigureStore`, `PassageStore`, `PassageIndex` | U1 | The facts block (Question 8) and the agent context |
| `ALL_TOOLS`, `ToolError`, `LibraryFault` | U2 | The tools and their errors |
| `AgentContext`, `EvidenceRecord` | U2 | Context of each run; one evidence record per conversation |
| `AgentAnswer` | U2 | The structured answer, bound with `ProviderStrategy(AgentAnswer, strict=True)` |
| `AnswerChecker` | U2 | `AnswerChecker(selection)`, one per question |

## 2. Changes to U0 Types (Change Request UC-4, Proposed)

UC-4 needs the approval of the four owners of U0. It is applied in U3 Code Generation, and only after that approval. Every new field has a default, so existing code and tests keep working.

### 2.1 `StepKind`

| Value | Meaning |
| --- | --- |
| `ANSWER_CHECK = "answer_check"` (new) | The code checks an answer against the evidence (Question 18). U4 must show it like the other kinds |

### 2.2 `ToolCallRecord`

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `name`, `arguments`, `returned_ids`, `error` | as now | as now | `error` holds the message of an error result, redacted and cut to 300 characters |
| `call_id` (new) | `str` | `""` | The ID of the tool call in the model message |
| `attempt` (new) | `int` | `1` | 1 or 2 |
| `status` (new) | `str` | `"ok"` | `ok`, `error` (an error result went back to the model), `blocked` (not executed, over the limit), or `failed` (the call ended the question: `LIBRARY_FAULT` or `TOOL_FAILURE`) |
| `error_code` (new) | `str \| None` | `None` | The `ToolError` code, `INVALID_ARGUMENTS`, `LIBRARY_FAULT`, or `TOOL_FAILURE` |
| `started_ms` (new) | `int` | `0` | Time from the start of the question to the start of the call |
| `duration_ms` (new) | `int` | `0` | Time the tool took; 0 for a blocked call |

### 2.3 `RunRecord`

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| The 17 fields of today | as now | as now | `drafts` holds the JSON text of each attempt's answer, or the text of an unreadable answer; `error` holds the redacted message of the error, cut to 300 characters |
| `log_version` (new) | `int` | `1` | The version of the line format |
| `run_id` (new) | `str` | `""` | Random ID of the question; also part of the message IDs (BR-U3-47) |
| `finished_at` (new) | `str` | `""` | UTC time when the question ended, ISO 8601 |
| `model` (new) | `str` | `""` | The model name from `Settings.llm_model`. It is not a secret and holds no URL |
| `status` (new) | `str` | `""` | `answered` or `error` |
| `error_code` (new) | `str \| None` | `None` | A code of Section 11 of the business rules, or `CANCELLED` |
| `executed_tool_calls` (new) | `int` | `0` | The calls that count towards the limit |
| `blocked_tool_calls` (new) | `int` | `0` | The calls that were not executed |
| `model_calls` (new) | `int` | `0` | The model calls of both attempts |
| `second_attempt_reason` (new) | `str \| None` | `None` | `check_failed` or `invalid_answer` |
| `output_errors` (new) | `list[str]` | `[]` | A summary of each unreadable answer, with field paths and messages |
| `failures_per_attempt` (new) | `list[int]` | `[]` | The number of check failures of each attempt |
| `removed_statement_count` (new) | `int` | `0` | As defined in BR-U3-62 (FR-8.8) |
| `anomalies` (new) | `list[str]` | `[]` | Anomalies that the tools recorded during this question |
| `faults` (new) | `list[str]` | `[]` | Library faults that the tools recorded during this question |

## 3. New Types of U3

### 3.1 `Conversation` (`agent/conversations.py`)

| Field | Type | Meaning |
| --- | --- | --- |
| `conversation_id` | `str` | Random, sent to the page |
| `thread_id` | `str` | Random, never leaves the backend |
| `selection` | `Selection` | Fixed for the life of the conversation |
| `evidence` | `EvidenceRecord` | Replaced only by a roll-back (BR-U3-51) |
| `started_at` | `datetime` | UTC |
| `last_used_at` | `datetime` | UTC; for the log and for debugging |
| `questions` | `int` | Questions answered, for the log |
| `answering` | `bool` | True while a question runs (BR-U3-46) |
| `closed` | `bool` | Set by `clear` or by a change of selection while a question runs; the conversation is deleted when that question ends |

### 3.2 `ConversationRegistry` (`agent/conversations.py`)

| Method | Behaviour |
| --- | --- |
| `__init__(checkpointer)` | The checkpointer of the service, used to delete threads |
| `resolve(conversation_id, selection) -> Conversation` | BR-U3-40. Kept from the approved design |
| `start_question(conversation_id, selection) -> Conversation` | Resolves and marks the conversation as answering in one step under the registry lock; raises `ConversationBusy` if it is already answering |
| `finish_question(conversation) -> None` | Clears `answering`, updates `last_used_at`, and deletes the conversation if it is `closed` |
| `get(conversation_id) -> Conversation \| None` | Kept from the approved design |
| `clear(conversation_id) -> None` | BR-U3-44 |

### 3.3 `QuestionFacts` (`agent/prompts.py`)

| Field | Type | Meaning |
| --- | --- | --- |
| `ticker`, `company_name` | `str` | From `CompanyStore.get_company` |
| `year_labels` | `list[str]` | One label per selected year, for example `FY2025 (ended Jan 31, 2025)` |
| `is_comparison` | `bool` | Two or three years |
| `line_items` | `dict[str, str]` | Key to label, from `FigureStore.line_item_labels()` |

### 3.4 Tool Activity Events (`agent/steps.py`, written by `ToolGateMiddleware`)

These are dictionaries written to the custom stream channel. They never leave the service.

| Event | Fields |
| --- | --- |
| `tool_started` | `call_id`, `name`, `arguments`, `at_ms` |
| `tool_finished` | `call_id`, `status` (`ok` or `error`), `error_code`, `error_message`, `returned_ids`, `duration_ms` |

### 3.5 Exceptions (`agent/middleware.py`, `agent/conversations.py`)

| Exception | Raised by | Becomes |
| --- | --- | --- |
| `ToolFailure(tool_name, exception_type, message)` | `ToolGateMiddleware`, for an exception that is not a `ToolError` | `TOOL_FAILURE` |
| `ModelCallFailed(exception_type, message)` | `ModelCallGuardMiddleware`, for a failed model call; `StructuredOutputValidationError` passes unchanged | `MODEL_ERROR` |
| `ConversationBusy(conversation_id)` | `ConversationRegistry.start_question` | `CONVERSATION_BUSY` |

### 3.6 Middleware (`agent/middleware.py`)

| Class | Hook | Behaviour |
| --- | --- | --- |
| `ModelCallGuardMiddleware` | `wrap_model_call` | Turns a failure of the model call into `ModelCallFailed` |
| `ToolCallLimitMiddleware` (LangChain) | `after_model` | `run_limit` of BR-U3-7, `exit_behavior="continue"` |
| `AnswerAtLimitMiddleware(run_limit)` | `wrap_model_call` | BR-U3-9 |
| `ContextWindowMiddleware(full_questions=2)` | `wrap_model_call` | BR-U3-50 |
| `ToolGateMiddleware(lock)` | `wrap_tool_call` | BR-U3-11, BR-U3-13 to BR-U3-16 |

`build_middleware(run_limit, tool_lock)` returns them in this order (BR-U3-12).

### 3.7 `QuestionRun` (`agent/service.py`, internal)

The state of one question while it runs: `run_id`, `started_at`, the start time for `elapsed_ms`, the steps so far, the tool-call records, the executed and blocked counts of each attempt, `limit_reached`, the drafts, the check results, the token usage of each model call, the output errors, the IDs of the thread's messages at the start, and the copy of the evidence record taken at the start.

### 3.8 `RunLogWriter` (`agent/run_log.py`)

| Method | Behaviour |
| --- | --- |
| `__init__(log_dir, secrets=())` | `secrets` holds the key, the base URL, and the SEC contact string, read from `Settings` by the caller |
| `write(record) -> None` | BR-U3-59 to BR-U3-64. Never raises |
| `path_for(day) -> Path` | `runs-{YYYY-MM-DD}.jsonl` in `log_dir` |

## 4. Public Interface for U4

`api/app.py` of U4 builds the service once and calls only these:

```python
class QuestionService:
    def __init__(self, model: BaseChatModel, index: PassageIndex, passages: PassageStore,
                 figures: FigureStore, companies: CompanyStore,
                 registry: ConversationRegistry, run_log: RunLogWriter,
                 checkpointer: InMemorySaver, *, model_name: str = "",
                 tool_call_limit: int = 10) -> None: ...
    def ask(self, request: QuestionRequest) -> Iterator[QuestionEvent]:
        """Yield StepEvents as they happen, then exactly one AnswerEvent or ErrorEvent."""
    def clear(self, conversation_id: str) -> None: ...
```

What U4 must handle:

- the step kind `ANSWER_CHECK` (after UC-4);
- the error codes of Section 11 of the business rules (none of them carries exception text);
- a conversation ID in the events that differs from the one sent, after a change of selection or after a restart;
- `CONVERSATION_BUSY`.

`ask` never raises for a question that cannot be answered: every failure becomes an `ErrorEvent`.

## 5. Relationships

- `QuestionService` holds one `ConversationRegistry`, one `RunLogWriter`, one `InMemorySaver`, the chat model, and the stores.
- A `Conversation` holds one `Selection`, one `EvidenceRecord`, and the ID of one thread in the checkpointer.
- A question builds one `AnswerChecker`, one `QuestionFacts`, one `QuestionRun`, and one or two agents (one per attempt).
- An agent run gets an `AgentContext` built from the stores and the conversation's evidence record.
- A question ends with one `RunRecord`, written as one line.

## 6. Differences From the Approved Application Design (Question 24)

The approved texts of `component-methods.md` and `services.md` stay as they are. Change request UC-5 appends a note to each that points to this table.

| Approved (application design) | Now | Reason |
| --- | --- | --- |
| `QuestionService.__init__(..., checker: AnswerChecker, ...)` | No `checker` argument; the service makes `AnswerChecker(selection)` for each question | A checker belongs to one selection (U2 after UC-3) |
| `QuestionService.__init__` has no company store | New argument `companies: CompanyStore`, and the keyword argument `model_name` | Facts block (Question 8); model name in the run log (Question 22) |
| `build_checked_answer(answer, result, limit_reached)` | `build_checked_answer(answer, result, evidence, limit_reached, attempt)` | U2 after UC-3 needs the evidence for figure rows and notes, and the attempt for the run log |
| `build_agent(model, checkpointer, tool_call_limit)` with `response_format=AgentAnswer` | `build_agent(model, checkpointer, *, run_limit, system_prompt, tool_lock)` with `response_format=ProviderStrategy(AgentAnswer, strict=True)` | The same strategy in tests and production (Question 3); facts block (Question 8); ordered tool calls (Question 6) |
| `build_middleware(tool_call_limit)`: a tool-error middleware and `ToolCallLimitMiddleware` | `build_middleware(run_limit, tool_lock)`: five middleware (BR-U3-12) | Answering at the limit (Question 5), ordered calls (Question 6), the three kinds of tool failure (Question 7), the context bound (Question 14) |
| `SYSTEM_PROMPT` and `build_retry_message(failures)` | `SYSTEM_PROMPT`, `build_facts`, `render_system_prompt(facts, calls)`, `build_retry_message(failures, evidence, calls_left)`, `build_format_retry_message(summary, calls_left)`, `render_checked_answer(answer)` | Questions 8, 11, and 13 |
| `steps_from_update(update, first_index, elapsed_ms)`, `count_tool_calls(update)`, `token_usage(update)` | Steps come from the custom events of `ToolGateMiddleware` and from the limit updates: `describe_tool_call`, `describe_tool_error`, `describe_second_attempt`, `describe_check`, `blocked_calls(update)`, `token_usage(message)`, `returned_ids(text)` | A step is sent just before the call runs (Question 20); `stream_mode=["updates", "custom"]` |
| `ConversationRegistry`: `resolve`, `clear`, `get` | The same, plus `start_question` and `finish_question` | One question at a time (Question 17) |
| `Conversation`: 5 fields | Plus `last_used_at`, `questions`, `answering`, `closed` | Questions 15 and 17; the run log |
| `RunLogWriter(log_dir)`, one file | `RunLogWriter(log_dir, secrets)`, one file per UTC day | Question 21; redaction (FR-10.2) |
| `services.md` failure table: "A tool raises `ToolError` or another error: the tool-error middleware turns it into a tool message" | A `ToolError` that the model can correct becomes a tool message; a `LibraryFault` gives `LIBRARY_FAULT`; another exception gives `TOOL_FAILURE` | BR-U2-55 (UC-3) and Question 7; RC-3 is proposed |
| `services.md` S1: memory is cleaned after a question | The same, plus a roll-back of the thread and the evidence after a failed question | Question 15 |
| `services.md` S1: `stream_mode="updates"` | `stream_mode=["updates", "custom"]` | Question 20 |
| `StepKind` has 7 values | Plus `ANSWER_CHECK` | Question 18, UC-4 |
| `RunRecord` as in U0 | Fields added with defaults | Question 22, UC-4 |

## 7. Notes to Append (Change Request UC-5)

These notes are appended when this design is approved. The approved text above them is not changed.

At the end of `component-methods.md`:

```text
Note (U3 Functional Design, approved {date}): the signatures of C6, C7, C9, and C10 as built differ from this document. Examples: QuestionService takes a CompanyStore and no AnswerChecker; build_agent uses ProviderStrategy(AgentAnswer, strict=True); build_checked_answer takes the evidence and the attempt. The full list, with the reason for each difference, is in aidlc-docs/construction/u3-agent-and-question-service/functional-design/domain-entities.md, Section 6. The text above is kept as approved.
```

At the end of `services.md`:

```text
Note (U3 Functional Design, approved {date}): S1 as built differs from this document in its failure handling. A library fault or a failure inside a tool ends the question with an error, as proposed in RC-3. A failed question is rolled back. Steps are streamed with stream_mode=["updates", "custom"]. The full list is in aidlc-docs/construction/u3-agent-and-question-service/functional-design/domain-entities.md, Section 6. The text above is kept as approved.
```
