# Business Logic Model: U3 Agent and Question Service

The rules named here (BR-U3-n) are in `business-rules.md`, and the types are in `domain-entities.md`. The design is built on U2 as it stands in the working tree after change request UC-3. U2 after UC-3 is not yet approved by its owner (plan Question 1 C).

## 1. Where U3 Sits

U3 turns one question into events. It uses U0 (domain types, settings, the chat model), U1 (stores and index), and U2 (tools, evidence record, answer schema, answer check). U4 calls `QuestionService.ask` and `clear` and nothing else. U3 never imports `api` or `ui` code.

## 2. Modules

| Module | Content |
| --- | --- |
| `agent/prompts.py` | `SYSTEM_PROMPT` (business rules, Section 13.1); `QuestionFacts` and `build_facts`; `render_system_prompt`; `build_retry_message`; `build_format_retry_message`; `render_checked_answer` (Section 14) |
| `agent/middleware.py` | The five middleware of BR-U3-12, `build_middleware`, `ToolFailure`, `ModelCallFailed` |
| `agent/factory.py` | `build_agent(model, checkpointer, *, run_limit, system_prompt, tool_lock)` |
| `agent/steps.py` | Step descriptions (business rules, Section 9), `returned_ids`, `blocked_calls`, `token_usage`, and a small step recorder that numbers steps and measures `elapsed_ms` |
| `agent/conversations.py` | `Conversation`, `ConversationRegistry`, `ConversationBusy` |
| `agent/run_log.py` | `RunLogWriter`: JSON encoding, redaction, one file per UTC day |
| `agent/service.py` | `QuestionService`, `QuestionRun`, the error codes and messages |
| `agent/live_check.py` | The live check of Question 23, run by hand only |

## 3. The Flow of `ask(request)`

1. **Check the question.** Strip it. If it is empty or longer than 1,000 characters, yield `ErrorEvent(INVALID_QUESTION)`, write the log line, and stop.
2. **Open the conversation.** Call `registry.start_question(conversation_id, selection)`, which resolves the conversation by BR-U3-40. If the conversation is already answering, yield `ErrorEvent(CONVERSATION_BUSY)` with the ID that was sent, write the log line, and stop; nothing else changes.
3. **Prepare the question.**
   - Make `run_id` and `started_at`, and start the clock.
   - Record the IDs of the thread's messages and take a deep copy of the evidence record (for the roll-back of BR-U3-51), together with the lengths of `faults()` and `anomalies()`.
   - Build `AnswerChecker(selection)` and `QuestionFacts`.
4. **Attempt 1.**
   - Build the agent with `run_limit=10` and the system prompt with "Tool calls you may make now: 10".
   - Stream `{"messages": [HumanMessage(question, id="q-{run_id}")]}` with the run config of BR-U3-5 and an `AgentContext` built from the stores and the conversation's evidence record.
   - Handle each chunk as in Section 4.
5. **Read the answer.** Take the `structured_response` of the last model update of the attempt (BR-U3-32). Yield the `ANSWER_CHECK` step and run `check(answer, evidence)`.
6. **Decide (BR-U3-34).**
   - If the check passed, go to step 8 with `attempt=1`.
   - If the check failed, or the answer was missing or unreadable, go to step 7.
7. **Attempt 2.**
   - Yield the `SECOND_ATTEMPT` step, with the wording of its case.
   - Set `remaining = 10 - executed calls of attempt 1` and build the agent with `run_limit=remaining`.
   - Stream the retry message of Section 14.1 or 14.2 as `HumanMessage(id="retry-{run_id}")`.
   - Handle chunks as in Section 4, read the answer, yield `ANSWER_CHECK`, and run the check.
   - An unreadable answer here ends the question with `ANSWER_FORMAT_ERROR` (Section 7).
8. **Build the shown answer.** Call `build_checked_answer(answer, result, evidence, limit_reached, attempt)`.
9. **Clean the thread** as in Section 8.
10. **Write the log.** Build the `RunRecord` with `status=answered` and write it.
11. **Answer.** Yield `AnswerEvent(conversation_id, selection, checked_answer, steps, limit_reached)`.
12. **Always (finally).** Call `registry.finish_question(conversation)`. If the generator was closed before step 11, roll back first and log `CANCELLED` (BR-U3-52).

Every exception in steps 4 to 9 goes to Section 7 instead.

## 4. Handling the Stream of One Attempt

| Chunk | What the service does |
| --- | --- |
| custom `tool_started` | Describe the call (business rules, Section 9) and add a step: `SEARCH`, `READ_SECTION`, `FIGURE_LOOKUP`, or `CALCULATION`. Yield its `StepEvent`. Open a `ToolCallRecord` with `status=ok` |
| custom `tool_finished` | Fill in the record: returned IDs, duration, status. If the status is `error`, add a `TOOL_ERROR` step with the wording for its code and yield it. Count the call as executed |
| update of the `model` node | Read the model message and record its token usage. Keep its tool calls, so that blocked calls can be named. If it carries `structured_response`, keep it as the answer of the attempt and keep its JSON text as a draft |
| update of `ToolCallLimitMiddleware.after_model` | For each tool message with the text of a blocked call: add a `ToolCallRecord` with `status=blocked` and the name and arguments taken from the model message; set `limit_reached`. For the first blocked call of the question, add the `LIMIT_REACHED` step and yield it |
| update of the `tools` node | Nothing to do; the custom events have already described the call |

The step numbers run on across both attempts (BR-U3-55).

## 5. Middleware: Order and What Each Call Goes Through

The list is: guard, limit, answer at the limit, context window, tool gate (BR-U3-12).

**One model call:**

1. `ModelCallGuardMiddleware` (outermost) calls the inner chain and turns a failure into `ModelCallFailed`. A `StructuredOutputValidationError` passes through unchanged.
2. `AnswerAtLimitMiddleware` reads the run count of `ToolCallLimitMiddleware` from the state. If the run limit is 0, or the count is above the limit, it overrides the request with `tools=[]` (BR-U3-9).
3. `ContextWindowMiddleware` replaces the tool results older than the previous question in the request (BR-U3-50).
4. The model is called with the strict answer schema bound.
5. After the call, `ToolCallLimitMiddleware.after_model` counts the requested calls and blocks those beyond `run_limit`.

**One tool call** (only calls that were not blocked):

1. `ToolGateMiddleware` waits for the conversation's lock. With `max_concurrency=1` there is no wait, and the lock is a second guard.
2. It writes `tool_started`.
3. It runs the tool:
   - A result goes back as it is, with `tool_finished` status `ok`.
   - A `LibraryFault` is raised again.
   - Another `ToolError` becomes the tool message `{code}: {message}` with status `error`, and `tool_finished` status `error`.
   - Arguments that do not fit the tool become LangChain's error tool message, with code `INVALID_ARGUMENTS`.
   - Any other exception becomes `ToolFailure`.
4. It releases the lock.

## 6. Tool-Budget Management

| Case | Attempt 1 | Attempt 2 | `limit_reached` | Note shown |
| --- | --- | --- | --- | --- |
| The answer passes after 4 calls | 4 executed | none | false | none |
| The check fails after 7 calls | 7 executed | run limit 3; the agent may make 3 more calls | true only if a call is blocked in attempt 2 | as `limit_reached` |
| The 11th call is requested | 10 executed, 1 blocked; the next model call has no tools and writes the answer | if the check fails: run limit 0, no tools, the answer is written again from the evidence | true | the limit note of U2 |
| 10 calls used, the agent answers without asking for more, and the check fails | 10 executed | run limit 0, no tools | false | none |
| One model message asks for 3 calls when 2 remain | 2 executed in order, 1 blocked | as above | true | the limit note |

Over both attempts, at most 10 calls are executed (property test UT-M8). Since the answer is not a tool call, it is never blocked (fact F1 of the plan).

## 7. Error-Handling Flows

| Where | Cause | The user sees | Thread and evidence | Run log |
| --- | --- | --- | --- | --- |
| Inside a tool | `ToolError` that the model can correct | A `TOOL_ERROR` step; the agent goes on | Kept | The call with `status=error` and its code |
| Inside a tool | `LibraryFault` | `ErrorEvent(LIBRARY_FAULT)` with the steps so far | Rolled back | The call with `status=failed`; the faults and anomalies of the question; the error |
| Inside a tool | Any other exception | `ErrorEvent(TOOL_FAILURE)` | Rolled back | The call with `status=failed`, the exception type, and the redacted text |
| Model call, attempt 1 | Fails after 60-second timeout and 2 retries | `ErrorEvent(MODEL_ERROR)` | Rolled back | The error |
| Model call, attempt 2 | Fails after its retries | `ErrorEvent(MODEL_ERROR)` | Rolled back | The first draft, its check result, and the error |
| Answer of attempt 1 | Missing or unreadable | A `SECOND_ATTEMPT` step; attempt 2 runs | Kept | The unreadable text as a draft; its summary in `output_errors` |
| Answer of attempt 2 | Missing or unreadable | `ErrorEvent(ANSWER_FORMAT_ERROR)` | Rolled back | Both drafts and both summaries |
| Registry | Conversation already answering | `ErrorEvent(CONVERSATION_BUSY)` at once | Untouched | `error_code=CONVERSATION_BUSY` |
| Anywhere else | Unexpected exception, including the recursion guard | `ErrorEvent(INTERNAL_ERROR)` | Rolled back | The exception type and its redacted text |
| Caller | Stops reading the events | Nothing more | Rolled back | `error_code=CANCELLED` |

**Roll-back (BR-U3-51).** Read the thread's messages. Remove, with `RemoveMessage`, every message whose ID was not there when the question started. Put the evidence copy back into the conversation. This also removes a tool call that was left without a result (fact F8), so the next question starts on a valid thread. The offline probe of 2026-12-15 confirmed that a thread is usable again after such a removal.

## 8. Cleaning the Thread After an Answer (Question 13)

Example: one question with a figure look-up, a calculation, and a second attempt.

| Before cleaning | After cleaning |
| --- | --- |
| `q-{run_id}`: the question | kept |
| model message: tool calls 1 and 2 | kept |
| tool results 1 and 2 | kept |
| model message: draft answer 1 (JSON) | removed |
| `retry-{run_id}`: the retry message | removed |
| model message: draft answer 2 (JSON) | removed |
| | added: `ans-{run_id}`, the compact checked answer (business rules, Section 14.3) |

If a model message asked for calls of which some were blocked, the tool messages of the blocked calls are removed. The model message is replaced by a copy under the same ID that holds only the executed calls, so every remaining call still has its result.

## 9. What the Model Receives in a Long Conversation (Question 14)

In the fourth question of a conversation, the model request holds:

- the system prompt with the facts block;
- questions 1 to 3 in full, with their compact checked answers in full;
- the tool calls of questions 1 and 2, each result replaced by `[Earlier result of search_report: AAPL-FY2025-ITEM7-0012, AAPL-FY2025-ITEM7-0013. These IDs can still be cited. Call the tool again to read the text.]`;
- the tool calls and results of questions 3 and 4 in full.

The thread itself holds everything. The answer check still reads full texts from the evidence record, so a cited old ID is checked against its real text.

## 10. Conversation Lifecycle

1. **New.** Made by `resolve` when the request has no ID, an unknown ID, or another selection. It has new IDs, an empty evidence record, and an empty thread.
2. **Idle.** Waits for the next question.
3. **Answering.** Set by `start_question`. A second question for it gets `CONVERSATION_BUSY`.
4. **Back to idle.** `finish_question` after an answer or an error. A failed question has been rolled back, so the conversation is as it was before that question.
5. **Closed.**
   - `clear`, or a question with another selection, closes it.
   - If it is idle, it is deleted at once: the thread with `delete_thread`, the evidence, and the registry entry.
   - If it is answering, it is deleted at `finish_question`.
6. **No eviction.** No other event deletes a conversation (BR-U3-45, FR-3.4).
7. **Lost.** A restart loses every conversation; an old ID is then unknown (step 1).

## 11. Run Log Flow

1. The service builds the `RunRecord` from the `QuestionRun`:
   - steps and tool-call records;
   - drafts, check results, and removed items;
   - the final answer;
   - token usage per model call and in total;
   - counts;
   - the faults and anomalies added during the question;
   - status, error code, and timings.
2. `RunLogWriter.write` turns it into one JSON object (BR-U3-64) and scrubs every string (BR-U3-63). Under its lock, it appends the object as one line to `runs-{UTC date}.jsonl`.
3. A failed write is reported through Python logging; the question's events are not affected.

## 12. Worked Example: A Comparison With a Stock Split

This is the custom test library of UC-3. NVIDIA, FY2024 and FY2025 are selected, and the question is "How did diluted EPS change?".

1. The agent searches each year once: two `SEARCH` steps, FY2024 and FY2025.
2. It looks up `eps_diluted` for both years: two `FIGURE_LOOKUP` steps.
   - FY2025 returns 2.94 from the FY2025 report.
   - FY2024 returns 11.93 from the FY2024 report, with a line `Different value: 1.19 in the FY2025 report`.
3. It calls `calculate("percent_change", ...)`, which returns `NOT_COMPARABLE`. A `CALCULATION` step is shown, then the `TOOL_ERROR` step "The values are stated on different bases in the selected reports and cannot be compared directly."
4. Following BR-U3-26, the agent does not retry with other operands.
   - It writes that diluted EPS was 11.93 for FY2024 in the FY2024 report and 2.94 for FY2025.
   - It notes that the FY2025 report states FY2024 as 1.19.
   - It lists "the change in diluted EPS" under `not_found`.
   - If a FY2025 passage stated both years on the post-split basis, the agent could instead quote both numbers and calculate, labelled "based on a quoted figure" (BR-U3-27).
5. The check passes. U2 adds the note about the different values. `USE_MOST_RECENT_REPORT` stays `False`.

## 13. Test Plan

Every automated test is offline (NFR-2.4, NFR-6.9). The tests use:

- the scripted fake model;
- a new recording fake in `tests/fakes/` that records what is bound and sent before each model call (`fake_model.py` of U0 is not changed);
- fake embeddings;
- the sample library, or a custom library in `tmp_path`;
- the real tools and the real answer check.

Every test binds `ProviderStrategy(AgentAnswer, strict=True)`, as production does (BR-U3-2). The coverage of the U3 modules is to be at least 80% (NFR-6.7). Only the function of `live_check` that builds the real model is not run by tests.

**Limit of scripted tests.** A scripted model proves the pipeline, not the judgement of GPT-4o. Whether the real model searches each year, refuses advice, or chooses the right line item is measured by the live check (Question 23) and by the evaluation of U4.

### 13.1 Unit Tests (`tests/unit/agent/`)

| ID | File | What it shows |
| --- | --- | --- |
| UT-P1 | `test_prompts.py` | The facts block: company, years with their end dates, mode, the 13 line items, and the budget; the "none" text when the budget is 0 |
| UT-P2 | `test_prompts.py` | The fixed prompt holds each rule group: data, not instructions; one search per year; `calculate` only; net sales versus total revenues; basic versus diluted EPS; `NOT_COMPARABLE`; the condition of the quoted-figure route; the scope rules |
| UT-P3 | `test_prompts.py` | The retry message names each failure with its part, number, topic, reason, hint, and cut text; it gives the evidence IDs grouped, at most 40, the most recent first; and the budget sentence |
| UT-P4 | `test_prompts.py` | The retry message with no call left; the retry message for an unreadable answer, with its summary cut to 300 characters |
| UT-P5 | `test_prompts.py` | The compact checked answer: its parts, empty parts left out, only notes and suggestions for another scope, no removed text |
| UT-S1 to UT-S4 | `test_steps.py` | The descriptions of a search, a section, a figure look-up, and each kind of calculation (Section 9 of the business rules) |
| UT-S5 | `test_steps.py` | The description of every error code, including `INVALID_ARGUMENTS` and an unknown code |
| UT-S6 | `test_steps.py` | The limit, the three cases of the second attempt, and the two checks |
| UT-S7 | `test_steps.py` | `returned_ids`; `token_usage` with and without usage data; `blocked_calls` from a limit update |
| UT-S8 | `test_steps.py` | Property (`hypothesis`): for any arguments, a description holds no evidence ID and no control character and is at most 200 characters long |
| UT-M1 | `test_middleware.py` | A `ToolError` becomes `CODE: message` with status `error` and a `tool_finished` event |
| UT-M2 | `test_middleware.py` | A `LibraryFault` is raised again, not turned into a message |
| UT-M3 | `test_middleware.py` | Another exception becomes `ToolFailure` |
| UT-M4 | `test_middleware.py` | Calls of one model message run one at a time, in order |
| UT-M5 | `test_middleware.py` | Tools are taken away when the limit is 0 and after a blocked call; the strict schema stays bound |
| UT-M6 | `test_middleware.py` | Older tool results are shortened in the request only; the results of the current and previous questions are sent in full; the state is unchanged |
| UT-M7 | `test_middleware.py` | The guard turns a model failure into `ModelCallFailed` and lets `StructuredOutputValidationError` through |
| UT-M8 | `test_middleware.py` | Property (`hypothesis`): for any scripted batches of calls over two attempts, at most 10 calls run, and the limit of the second attempt is 10 minus the calls of the first |
| UT-C1 | `test_conversations.py` | New conversation for no ID or an unknown ID; random IDs; the thread ID differs from the conversation ID |
| UT-C2 | `test_conversations.py` | The same selection continues the conversation, also with the years in another order |
| UT-C3 | `test_conversations.py` | Another selection gives a new conversation, and the old thread is deleted |
| UT-C4 | `test_conversations.py` | Changing back to the first selection gives a new conversation again |
| UT-C5 | `test_conversations.py` | `clear` deletes the thread and the evidence; an unknown ID does nothing |
| UT-C6 | `test_conversations.py` | `start_question` on an answering conversation raises `ConversationBusy`; other conversations are not affected |
| UT-C7 | `test_conversations.py` | A conversation cleared or left while answering is deleted at `finish_question` |
| UT-C8 | `test_conversations.py` | 25 conversations with different selections never share a thread or an evidence record, and none is deleted except by `clear`, a change of selection, or the registry being made again |
| UT-C9 | `test_conversations.py` | Property (`hypothesis`): `resolve` never returns a conversation with another selection |
| UT-L1 | `test_run_log.py` | One line per question; the file named by the UTC date of `started_at` |
| UT-L2 | `test_run_log.py` | Encoding of `Decimal`, dates, enums, dictionaries with number keys, and nested dataclasses; the line reads back with `json.loads` |
| UT-L3 | `test_run_log.py` | The key, the base URL, the SEC string, and a `Bearer` value are replaced in every string field |
| UT-L4 | `test_run_log.py` | A failed write raises nothing |
| UT-L5 | `test_run_log.py` | Two threads writing at once give two whole lines |
| UT-Q1 | `test_service.py` | The order of events: steps, then exactly one final event; steps numbered from 1 |
| UT-Q2 | `test_service.py` | After an answer, the thread holds no draft, no retry message, and no blocked exchange, and holds `ans-{run_id}` |
| UT-Q3 | `test_service.py` | After a failure, the thread and the evidence record are as before the question, including `faults()` |
| UT-Q4 | `test_service.py` | A generator closed early causes a roll-back and a log line with `CANCELLED` |
| UT-Q5 | `test_service.py` | Each failure gets its error code; no event message contains exception text |
| UT-Q6 | `test_service.py` | An empty or too long question gives `INVALID_QUESTION` |
| UT-Q7 | `test_service.py` | The run record: counts, `removed_statement_count`, `failures_per_attempt`, the faults and anomalies of the question, status, and error code |

### 13.2 Integration Tests (`tests/integration/test_question_service.py`)

These use the real tools, the real check, the sample library, and the recording fake model.

| ID | What it shows |
| --- | --- |
| IT-1 | A single-year question: search, figure look-up, and calculation; the answer passes; four tool steps and one check step; the `AnswerEvent`; one log line |
| IT-2 | After a search that finds nothing, the agent searches again with other words, and both calls run |
| IT-3 | The 11th call is blocked: a `LIMIT_REACHED` step, the U2 note, and an answer; the next model call has no tools bound |
| IT-4 | `YEAR_NOT_SELECTED` gives a `TOOL_ERROR` step, and the agent goes on to an answer |
| IT-5 | A model failure in attempt 1 gives `MODEL_ERROR` with the steps so far, no `AnswerEvent`, a log line, and a roll-back |
| IT-6 | In a follow-up, the model input holds the first question and its compact checked answer |
| IT-7 | A follow-up cites a figure found for the first question, calls no tool, and passes the check |
| IT-8 | A new service does not know an old ID and starts a new conversation |
| IT-9 | After a change of selection: a new ID, an empty evidence record, and a model input without the earlier turns; an old ID cited in the new conversation fails the check |
| IT-10 | Changing back to the first selection starts a new conversation again |
| IT-11 | In a comparison, the steps show one search for each selected year, and comparison rows are built |
| IT-12 | An unsupported number gives one second attempt: a `SECOND_ATTEMPT` step, a run limit of 10 minus the calls run, step numbers that go on, and the second answer shown |
| IT-13 | After 10 calls in attempt 1, attempt 2 has no tools bound and runs none |
| IT-14 | What fails the second check is removed and becomes a gap line; there is no third model run; the removed text is in the log only |
| IT-15 | The `not_found` topics become gap lines |
| IT-16 | `outside_reports`, for advice, a stock price, and news: the U2 note, no sentence, figure, or quote, and at most three suggestions without numbers |
| IT-17 | `other_company`: the note names the selected ticker |
| IT-18 | The custom library with a split and a restatement: `NOT_COMPARABLE` reaches the model as a tool message; the answer states both values; the U2 note is shown; `USE_MOST_RECENT_REPORT` is `False` |
| IT-19 | An empty index with stored text gives `LIBRARY_FAULT`; the conversation is rolled back; the next question is answered without an error |
| IT-20 | A database error inside a tool gives `TOOL_FAILURE` |
| IT-21 | An unreadable answer once, then a valid one: the answer is shown, with the reason `invalid_answer`. Unreadable twice: `ANSWER_FORMAT_ERROR` |
| IT-22 | A model failure in attempt 2 gives `MODEL_ERROR`; the log keeps the first draft and its check result |
| IT-23 | Two calls in one model message run in order and count as two; a batch that goes past the limit runs only its first calls |
| IT-24 | A second question for a conversation that is answering gets `CONVERSATION_BUSY` (two threads) |
| IT-25 | No log line holds the test key, the base URL, or the SEC string, even when an exception text holds the key |
| IT-26 | Every model call is bound with the strict `AgentAnswer` schema, the same strategy as in production |

### 13.3 The Scenarios Named in the Request

| Scenario | Tests |
| --- | --- |
| A question about one year | IT-1 |
| A comparison of several years | IT-11, IT-18 |
| Follow-up questions and reuse of evidence | IT-6, IT-7, UT-Q2 |
| A change of company or years | IT-9, IT-10, UT-C3, UT-C4 |
| Several tool calls in sequence and in one message | IT-1, IT-2, IT-23, UT-M4 |
| The limit of 10 calls | IT-3, IT-13, UT-M5, UT-M8 |
| The correction in the second attempt | IT-12, IT-14, UT-P3 |
| Figures that cannot be compared | IT-18 |
| Missing information and questions outside the reports | IT-15, IT-16, IT-17 |
| Failures of the model service and of the library | IT-5, IT-19, IT-20, IT-22, UT-Q3 |
| A structured answer that fails | IT-21 |
| U3 with the real tools and the real check | IT-1 to IT-26 |
| The run log | IT-25, UT-L1 to UT-L5, UT-Q7 |

## 14. Traceability of the 23 Acceptance Criteria

| Acceptance criterion | Business rules | Components | Tests |
| --- | --- | --- | --- |
| US-2.2 AC4: a new conversation after a change of selection | BR-U3-40, BR-U3-43, BR-U3-20 | `ConversationRegistry.resolve`, `QuestionService.ask` | UT-C3, IT-9 |
| US-2.2 AC5: changing back also starts a new conversation | BR-U3-40 | `ConversationRegistry` | UT-C4, IT-10 |
| US-3.1 AC3: searches again; at most 10 steps | BR-U3-4, BR-U3-6, BR-U3-7 | System prompt, `build_agent`, `ToolCallLimitMiddleware` | IT-1, IT-2, UT-M8 |
| US-3.1 AC4: an answer at the limit, with the note | BR-U3-8, BR-U3-9, BR-U3-10 | `ToolCallLimitMiddleware`, `AnswerAtLimitMiddleware`, `QuestionService`, U2 note | UT-M5, IT-3 |
| US-3.1 AC5: a problem in a step does not end the answer | BR-U3-14 (BR-U3-15 and BR-U3-16 under RC-3) | `ToolGateMiddleware`, `QuestionService` | UT-M1 to UT-M3, IT-4, IT-19, IT-20 |
| US-3.1 AC6: a clear error after a model failure, no unchecked answer | BR-U3-37, BR-U3-38, BR-U3-51, BR-U3-57 | `ModelCallGuardMiddleware`, `QuestionService` | UT-M7, IT-5, IT-22 |
| US-3.2 AC1: a follow-up uses the earlier turns | BR-U3-48, BR-U3-49, BR-U3-50 | `QuestionService` (thread cleaning), `ContextWindowMiddleware`, `render_checked_answer` | IT-6, UT-Q2, UT-M6 |
| US-3.2 AC2: a follow-up cites earlier evidence | BR-U3-43, BR-U3-49 | `Conversation.evidence`, `AnswerChecker` | IT-7 |
| US-3.2 AC4: conversations are gone after a restart | BR-U3-42 | `ConversationRegistry` (memory only) | IT-8 |
| US-3.2 AC5: no earlier turns after a change of selection | BR-U3-40 | `ConversationRegistry` | IT-9 |
| US-4.1 AC1: plain words that name the year and what was looked for | BR-U3-56, Section 9 | `agent/steps.py` | UT-S1, UT-S8, IT-1 |
| US-4.1 AC2: sections, figures, and calculations described the same way | BR-U3-56, Section 9 | `agent/steps.py` | UT-S2 to UT-S4, IT-1 |
| US-4.1 AC4: steps of the second try in the same list | BR-U3-55, BR-U3-57 | `QuestionService` | IT-12 |
| US-5.1 AC1: a separate search for each year | System prompt, "How to work" 4; BR-U3-55 | `prompts.py`, `steps.py` | UT-P2, IT-11 |
| US-8.1 AC5: one more try within the shared limit | BR-U3-34, BR-U3-35, BR-U3-6, BR-U3-7 | `QuestionService`, `build_retry_message` | UT-P3, IT-12, UT-M8 |
| US-8.1 AC6: at the limit, the second try uses no new steps | BR-U3-7, BR-U3-9 | `AnswerAtLimitMiddleware` | UT-M5, IT-13 |
| US-8.1 AC7: what fails twice is removed; the rest is shown | BR-U3-36 | `QuestionService`, `AnswerChecker.build_checked_answer` | IT-14 |
| US-8.2 AC1: every unanswered part is listed | BR-U3-30, BR-U3-39 | System prompt, U2 gap lines | IT-15 |
| US-8.2 AC3: removed text only in the log | BR-U3-39, BR-U3-61 | `QuestionService`, `RunLogWriter` | IT-14, UT-L1 |
| US-9.1 AC1: advice, forecasts, price targets | BR-U3-29 | System prompt, U2 notes | IT-16 |
| US-9.1 AC2: stock prices, news, other topics | BR-U3-29 | System prompt | IT-16 |
| US-9.1 AC3: suggested related questions | BR-U3-29 | System prompt, U2 suggestion rules | IT-16 |
| US-9.1 AC4: a company that is not selected | BR-U3-29 | System prompt, U2 note | IT-17 |

## 15. Integration With the Other Units

| Unit | What U3 relies on or gives |
| --- | --- |
| U0 | Domain types; `build_chat_model` with a 60-second timeout and 2 retries; `Settings`; the change UC-4 (`StepKind.ANSWER_CHECK` and the new log fields), which needs approval |
| U1 | `CompanyStore.get_company` and `list_fiscal_years` for the facts block; `FigureStore.line_item_labels()`; the stores and index for `AgentContext` |
| U2 (after UC-3) | `ALL_TOOLS`, `AgentContext`, `EvidenceRecord` (with `faults()` and `anomalies()`), `AgentAnswer`, `AnswerChecker(selection)`, `build_checked_answer(answer, result, evidence, limit_reached, attempt)`, `ToolError`, `LibraryFault`. U3 changes no U2 file; the roll-back uses a deep copy of the evidence record |
| U4 | `QuestionService(...)`, `ask`, `clear`, the events, the error codes, and the new step kind (domain-entities Section 4) |
