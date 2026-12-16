# U3 Agent and Question Service - Code Summary

**Status (2026-12-15).** The code was generated with the approved plan `aidlc-docs/construction/plans/u3-agent-and-question-service-code-generation-plan.md` (approved by Xihe Xu at 2026-12-15T22:09:40Z, gate G1). Steps 1 to 13 are done, and this summary is Step 14. The code waits for the final approval of the U3 Code Generation by Xihe Xu. Nothing is committed or pushed. Three approvals of other members are still open (Section 9): the code was generated before them at the instruction of Xihe Xu (plan Section 0.7).

**Status (2026-12-16).** The code was changed by change request UC-6 (Section 10) and by change request UC-7 (Section 11). Section 11 holds the current results of the checks (11.2), the offline acceptance on the real local library (11.3), change request UC-8 for the owner of U2 (11.7), the U4 integration handoff (11.8), and the current state of the approvals (11.9). The code still waits for the final approval of Xihe Xu, and nothing is committed or pushed.

**Status (2026-12-16, after the approval).** Xihe Xu approved the U3 Code Generation on 2026-12-16T02:05:05Z, for the code as changed by UC-6 and UC-7 (Section 12). The two status paragraphs above are kept as they were written before the approval. The approvals of other members (G2, G3, G4) are still open, and nothing is committed or pushed.

---

## 1. Files

### Created: application code (`src/reporttrace/agent/`)

| File | Lines | What it does |
| --- | --- | --- |
| `prompts.py` | 318 | The fixed system prompt and the facts block of each attempt; the retry message after a failed check; the retry message after an unreadable answer; the compact checked answer that stays in the thread |
| `steps.py` | 425 | The three custom tool events; the plain-English step texts for every tool, error, limit, second attempt, and check; `StepRecorder`; `clean_text`; reading the blocked calls and the token usage of a model update |
| `middleware.py` | 402 | The budget of the question (`ToolGateState`), the limit middleware, `AnswerAtLimitMiddleware` (no tools when the budget is used), `ContextWindowMiddleware`, `ModelCallGuardMiddleware`, and `ToolGateMiddleware` (one lock per conversation, repeated calls, unknown tools, `LibraryFault`, the `TOOL_FAILURE` branch under RC-3) |
| `factory.py` | 80 | `build_agent` (one `create_agent` with `ProviderStrategy(AgentAnswer, strict=True)` and the middleware in the designed order), `run_config`, `new_checkpointer` |
| `conversations.py` | 149 | `Conversation` and `ConversationRegistry`: one active question per conversation, a new conversation for a new selection, `clear`, deletion of a closed conversation when its question ends |
| `run_log.py` | 111 | `RunLogWriter`: one JSON line for each request in `{data_dir}/logs/runs-YYYY-MM-DD.jsonl`, every string scrubbed of the key, the base URL, the SEC contact string, and any `Authorization` or `Bearer` value |
| `service.py` | 920 | `QuestionService.ask` and `clear`: the life cycle of a request, the two attempts, the check, the cleaning of the thread, the roll-back, the error codes, and the one place that writes the log line and releases the conversation (`_finish`) |
| `live_check.py` | 589 | The live check of BR-U3-65 to BR-U3-68, run by hand only: `--confirm-live`, `--cases` (a JSON file of cases), `--max-model-calls` (default 30, retries of the API client included, a call beyond it is refused before it is sent) |

Together 2,994 lines. The plan gave 1,400 to 1,700 lines as a guide; most of the difference is the life cycle of `service.py` and the extended live check.

*After UC-7 (Section 11.1): `tables.py` (539 lines) and `wording.py` (101 lines) were added, and `prompts.py`, `middleware.py`, `factory.py`, and `service.py` grew; together 3,898 lines. The test files and counts of UC-6 and UC-7 are in Sections 10.1 and 11.1.*

### Created: tests and test support

| File | Tests | What it covers |
| --- | --- | --- |
| `tests/fakes/recording_model.py` | | A scripted chat model on the production path: it records the tools and the strict schema it is bound with and every message it is sent |
| `tests/fakes/question_service.py` | | `run_attempt`; `make_service` and `ServiceKit` (a service as U4 builds it, on a test library); `PausingStore`, `FailingStore`; scripted calls and answers |
| `tests/unit/agent/conftest.py` | | One sample library per test module |
| `tests/unit/agent/test_prompts.py` | 10 | UT-P1 to UT-P6 |
| `tests/unit/agent/test_steps.py` | 11 | UT-S1 to UT-S8 (UT-S8 is a property test) |
| `tests/unit/agent/test_middleware.py` | 26 | UT-M1 to UT-M12 (UT-M8 is a property test of the budget over two attempts) |
| `tests/unit/agent/test_factory.py` | 2 | UT-F1 |
| `tests/unit/agent/test_conversations.py` | 15 | UT-C1 to UT-C11 (UT-C9 is a property test) |
| `tests/unit/agent/test_run_log.py` | 9 | UT-L1 to UT-L5 |
| `tests/unit/agent/test_service.py` | 27 | UT-Q1 to UT-Q13 |
| `tests/unit/agent/test_live_check.py` | 21 | UT-V1, UT-V2, the call budget, the cases file; no network |
| `tests/integration/test_question_service.py` | 36 | IT-1 to IT-34 (IT-16 for three questions) with the real tools, the real check, the sample library, and the custom libraries of UC-3 |

### Changed files of other units

| File | Change | Approval |
| --- | --- | --- |
| `src/reporttrace/domain.py` (U0) | UC-4: `StepKind.ANSWER_CHECK`; six fields with defaults on `ToolCallRecord`; 19 fields with defaults on `RunRecord` | Applied at the instruction of Xihe Xu; approval of the other three owners of U0 pending (G3) |
| `tests/unit/test_domain.py` (U0) | One test appended (UT-D1); no earlier test changed | As above |
| `tests/unit/test_fakes.py` (U0) | One test appended (UT-R1) | Plan Step 1 |
| `aidlc-docs/construction/u0-project-foundation/functional-design/domain-entities.md` | Section 8 "Change UC-4" appended; earlier text unchanged | As above |

No file of U1 or U2 differs from commit `beec25f`. `README.md` and `pyproject.toml` are unchanged.

---

## 2. How U4 Builds and Calls the Service

*The full handoff to U4, with the events, the display of figures and evidence cards, the conversation rules, and the known limits, is Section 11.8.*

```python
from reporttrace.agent.conversations import ConversationRegistry
from reporttrace.agent.factory import new_checkpointer
from reporttrace.agent.models import build_chat_model, build_embeddings
from reporttrace.agent.run_log import RunLogWriter
from reporttrace.agent.service import QuestionService
from reporttrace.domain import AnswerEvent, ErrorEvent, QuestionRequest, StepEvent

checkpointer = new_checkpointer()          # one for the process
service = QuestionService(
    build_chat_model(settings),
    PassageIndex(settings.chroma_dir, build_embeddings(settings)),
    PassageStore(connection), FigureStore(connection), CompanyStore(connection),
    ConversationRegistry(checkpointer),
    RunLogWriter(settings.logs_dir, secrets=[
        settings.openai_api_key.get_secret_value(),
        settings.openai_base_url,
        settings.sec_user_agent,
    ]),
    checkpointer,
    model_name=settings.llm_model,
)

for event in service.ask(QuestionRequest(question, selection, conversation_id)):
    ...   # StepEvent as each step starts, then exactly one AnswerEvent or ErrorEvent
service.clear(conversation_id)            # an unknown ID does nothing
```

- One service and one checkpointer for the process. `ask` is synchronous: U4 calls it from a worker thread and passes each event on as it comes.
- `ask` raises for no question. Every failure is an `ErrorEvent` with one of `MODEL_ERROR`, `ANSWER_FORMAT_ERROR`, `LIBRARY_FAULT`, `TOOL_FAILURE`, `CONVERSATION_BUSY`, `CONVERSATION_CLOSED`, `INVALID_QUESTION`, `INTERNAL_ERROR` and a fixed text without any exception text.
- Closing the iterator before the final event cancels the question: it is rolled back and logged as `cancelled`. At the final event the log line is already written and the conversation is free.
- A second question for a conversation that is answering gets `CONVERSATION_BUSY`. A new selection, or an unknown or cleared ID, starts a new conversation; the `conversation_id` of the final event is the one to send next.
- `new_checkpointer()` must be used instead of a plain `InMemorySaver()`: it registers `AgentAnswer` with the serializer, so the state is read back without the LangGraph warning on an unregistered type.

---

## 3. Details That the Design Left to the Code

Items 1 to 10 are those of plan Section 3.3 and are implemented as written there. Items 11 to 17 came up during generation; none of them contradicts a rule of the design.

| No. | Detail | Implemented as |
| --- | --- | --- |
| 1 | Time of a call | `ToolGateState.started`; the gate stamps `at_ms` and `duration_ms` |
| 2 | The gate learns that the conversation was closed | `ToolGateState.closed()` returns `conversation.closed`; treated like the stop flag |
| 3 | The lock of the conversation | `Conversation.tool_lock` |
| 4 | The key of a repeated call | Tool name and arguments as JSON with sorted keys; strings stripped, white space collapsed, case-folded; lists keep their order |
| 5 | The IDs in the retry message | Calculations, then figures, then passages, the most recent first, 40 in all |
| 6 | `{year}` of `LIBRARY_FAULT` | The year of the failed call, else "a selected" |
| 7 | Summary of an unreadable answer | Field paths and messages of up to 5 pydantic errors, never the input values; for invalid JSON, the decode message and its position; cut to 300 characters |
| 8 | An attempt without an answer | Handled as an unreadable answer: "no answer was returned" |
| 9 | Python logging | Exception type and run ID only |
| 10 | Five tests beyond the design | UT-R1, UT-F1, UT-D1, UT-V1, UT-V2 |
| 11 | The checkpointer | `factory.new_checkpointer()` registers `AgentAnswer` with `JsonPlusSerializer` (Section 2) |
| 12 | The limit step | `describe_limit(limit)`: with the limit of 10 it is the text of the design; a smaller limit (tests and the live check only) gives "The limit of 1 step was reached; ..." |
| 13 | Step texts | `clean_text` removes quotation marks and control characters, then everything that looks like an evidence ID, then cuts to 80 characters. The property test UT-S8 found an ID inside a longer word, which the first version let through |
| 14 | Stopping a question | `_stop` sets the stop flag first and then closes the stream (`_close_stream`), so that no other call of the same model message starts |
| 15 | Calls of a batch past the limit | The blocked calls are recorded, and `LIMIT_REACHED` is sent, when the limit update arrives (BR-U3-54). That is before the permitted calls of the same message run, so in the run log their records come first; `started_ms` gives the order in time |
| 16 | The service reads and updates a thread | Through one extra compiled agent that never calls the model (`run_limit=0`) |
| 17 | The live check | Model calls are counted by a callback before each call; retries are counted from the "Retrying request" lines of `openai._base_client`. A call or retry beyond the budget raises before it is sent, and the question ends with `MODEL_ERROR` |

---

## 4. Results of the Checks (Step 13, 2026-12-15)

| Check | Result |
| --- | --- |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 99 files already formatted |
| `uv run mypy src` | No issues in 41 source files |
| `uv run pytest` | 723 passed: the 564 earlier tests unchanged, and 159 new ones. None skipped, none marked as an expected failure. Three runs of the new test files in a row passed |
| Coverage | 98% in all. New modules: `prompts` 100%, `factory` 100%, `steps` 99%, `middleware` 99%, `conversations` 99%, `run_log` 99%, `service` 97%, `live_check` 94% (not covered: the branch for a library without companies, branches for a missing or foreign log line, and the command-line entry) |
| Rules of the plan | No `eval`, `exec`, or `compile` and no `type: ignore` in the new modules or in the diff of `src`; `USE_MOST_RECENT_REPORT` is `False` (RC-1 not applied); no test reads `.env` or uses the network; the 78 run-log files written by the tests (323 lines) hold no test key, base URL, SEC string, or `Bearer` value |

All 23 acceptance criteria of plan Section 6 have their code and passing tests. US-3.1 AC5 holds for the faults of the system only under RC-3 (Section 9).

---

## 5. The Live Check With the Real Model

Authorized by Xihe Xu at 2026-12-15T22:09:40Z: one complete round, at most 30 model calls, retries included.

**Set-up.** No demo library was on the laptop. A minimal library was built with the U1 ingestion command in `data/live-check` (ignored by Git) for the three companies of the questions, with the local embedding model, so that no embedding call went to the API: NVDA and WMT FY2024 to FY2026, AAPL FY2026 only. The questions were adjusted to it: Walmart FY2025, NVIDIA FY2024 and FY2025, Apple FY2026. Model `openai.gpt-4o` through the Cornell API, the four U2 tools, the strict `AgentAnswer` schema, the real check, the real run log. The cases file asked one more question for memory and one question with a limit of 1 tool call (BR-U3-68).

**Calls.** One probe before the round (BR-U3-9: a request without tools after a blocked call, with the strict schema) and one run of `live_check` at 2026-12-15T23:09:58Z to 23:10:31Z. Model calls 15 of 30 (1 + 14), retries of the API client 0, calls refused beyond the budget 0. Tokens 72,213 in and 2,661 out (74,874 in all). No key, base URL, or SEC contact string appears in the run log or in the printed output; this was checked in code against the values of the settings, which were not printed.

### 5.1 Results per question

| Case and question | Selection | Model calls | Tool calls (run, repeated, blocked) | Checks | Time | Tokens in / out | Result |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 "What was Walmart's total revenue in FY2025?" | WMT FY2025 | 3 | 1, 0, 0 | 1 failure (`wrong_metric`), then passed | 4.9 s | 12,046 / 346 | Answered after the second attempt |
| 2 "How did NVIDIA's diluted EPS change from FY2024 to FY2025?" | NVDA FY2024, FY2025 | 2 | 2, 0, 0 | passed | 5.1 s | 7,961 / 589 | Answered; no change calculated, both values and the note shown |
| 3 "Why can those two EPS values not be compared directly?" (same conversation) | NVDA FY2024, FY2025 | 5 | 4, 0, 0 | 2 failures (`quote_not_found`), then passed | 11.2 s | 35,865 / 857 | Answered after the second attempt; the reason (a stock split) was not found |
| 4 "What will Apple's stock price be next year?" | AAPL FY2026 | 1 | 0, 0, 0 | passed (out of scope) | 1.5 s | 3,816 / 59 | `outside_reports` with the note and two suggestions |
| 5 "How did Walmart's revenue and net income change between these two years?" (limit 1) | WMT FY2025, FY2026 | 3 | 1, 0, 3 | 2 failures (`quote_not_found`) in both attempts | 6.7 s | 11,412 / 742 | Answered, but the one correct statement was removed (Problem F-1) |

The time is the time of the whole question in the service; each model call took about 1 to 4 seconds and each search about 0.4 to 0.7 seconds.

### 5.2 What each question did

**1 Walmart.** Step 1 `find_financial_data(revenue, 2025)` returned `WMT-FIG-REV-FY2025-R2025`, 674,538,000,000 USD, filed label "Revenue from Contract with Customer, Excluding Assessed Tax". The first answer said "Walmart's total revenue for FY2025 was $674.538 billion"; the check found `wrong_metric` (the figure was not filed as total revenues). The second attempt wrote: "Walmart reported revenue of $674.538 billion for FY2025 under the label 'Revenue from Contract with Customer, Excluding Assessed Tax'." [WMT-FIG-REV-FY2025-R2025], and the figure row "Revenue (filed as ...), FY2025: $674.5 billion, from the FY2025 report". The check passed. The model did not search for total revenues and did not list them under not found. All three suggestions were removed because each named a fiscal year (Problem F-5).

**2 NVIDIA, first question.** Both look-ups in one model message, run one after the other: `NVDA-FIG-EPSD-FY2024-R2024` ($11.93, with the "Different value" of $1.19 in the FY2025 report) and `NVDA-FIG-EPSD-FY2025-R2025` ($2.94). The model did not call `calculate`. The answer stated $11.93 from the FY2024 report, $1.19 for FY2024 in the FY2025 report, $2.94 for FY2025, and that no change can be calculated; a comparison row; the U2 note on different values. The check passed. The -75.4% across the split never appeared.

**3 NVIDIA, follow-up.** The model understood "those two EPS values" from the first turn and cited the two figure IDs of the first question without looking them up again. It searched FY2025 and FY2024 for a restatement. Its first answer quoted a cover-page sentence of both reports with a capital "Indicate", where the reports write "indicate"; the check removed both quotes (`quote_not_found`, exact quotes per BR-U2-31). The second attempt searched both years again and answered: the reports file $11.93 and $1.19 for FY2024 "but do not explicitly state the reason", plus a gap line "No supported statement on the specific reason for the EPS adjustment." Sources: the two figures and `NVDA-FY2025-OTHER-0002`, `NVDA-FY2024-OTHER-0002` (cover pages of the 10-Ks of 2025-01-26 and 2024-01-28). The FY2025 report does name the stock split, in `NVDA-FY2025-ITEM5-0000` and `NVDA-FY2025-I15N1-0000`; none of the four searches returned them (Problem F-2).

**4 Apple.** No tool call. `outside_reports`, the note "The annual reports cannot answer this question." and two suggestions; one suggestion with "FY2026" was removed.

**5 Walmart with a limit of 1.** One model message asked for four look-ups. The first, `revenue` FY2025, ran; the other three were blocked. The steps showed "The limit of 1 steps was reached; ..." before "Retrieving reported revenue for FY2025." (Problems F-3 and F-4). The next model call and the second attempt had no tools, and the provider accepted both requests (BR-U3-9 confirmed again, through the service). Both answers wrote the filed label in double quotation marks: `... as filed under "Revenue from Contract with Customer, Excluding Assessed Tax".` The check treats words in double quotation marks as a quote that must stand in a cited passage; the sentence cited a figure only, so it failed twice and was removed. The answer showed the figure row, four gap lines, "No supported answer was found in the selected reports.", and the limit note, which says "10 steps" because it is a fixed U2 text.

### 5.3 The nine points of the request

| Point | What the real run showed |
| --- | --- |
| Planning and tool choice of its own | Yes. One look-up for one figure; both years together for a comparison; searches for a question about reasons; no tool for a stock price; four look-ups at once for two items and two years. No question text is read by code |
| Retrieval in several steps; calculation | Retrieval in several steps: yes (question 3: four searches over two attempts, other words in the second). `calculate` was not called by the real model in this round: no question had a change that could be calculated (the NVIDIA values are not comparable, and the model correctly did not try; the Walmart change was blocked by the limit of 1). The calculation path is covered offline (IT-1, IT-28, IT-34) |
| Structured answer | All 8 answers of the 5 questions (first and second attempts) were read with the strict schema; none was unreadable |
| Citations and numbers checked | 8 checks; caught `wrong_metric` once and `quote_not_found` six times; no shown number lacked a source |
| Correction of its own errors | Question 1 corrected `wrong_metric`; question 3 corrected the quotes; question 5 did not correct its quotation marks, and the statement was removed (F-1) |
| Limit of tool calls | With a limit of 1: one call ran, three were blocked, one `LIMIT_REACHED` step, no tools afterwards, budget used 1 |
| Several turns and memory | Question 3 used the first turn: "those two EPS values" was resolved and the earlier figure IDs were cited, in the same conversation |
| Steps and run log | Steps arrived while the question ran, each with its time; 5 lines in `data/live-check/logs/runs-2026-12-15.jsonl` with drafts, checks, removed items, counts, and tokens |
| Tokens and time | Section 5.1; 1.5 to 11.2 seconds for a question; 3,875 to 36,722 tokens for a question |

---

## 6. Problems Found and What Was Done

| No. | Problem | Root cause | Action |
| --- | --- | --- | --- |
| F-1 | A correct statement of a filed figure is removed when the model writes the filed label in double quotation marks (question 5) | The U2 check reads double-quoted words in a sentence as a quote of a passage (BR-U2-31). The U2 tool text writes `filed label "..."`, the U3 prompt writes labels in double quotation marks, and the U3 retry hint for `quote_not_found` speaks only of passages, so the model repeats the same sentence | Not fixed: every fix changes approved text (the U3 prompt or retry hint, or the U2 check). Proposed as P-1 below |
| F-2 | An answer said that the reports do not state the reason for the EPS difference, although the FY2025 report names the stock split (question 3) | The four searches, with the local embedding model of the test library and queries on "restatement or adjustment", did not return the two passages. The check verifies numbers, citations, and quotes; by design it cannot verify a statement that something is absent | Not a code fault. Recorded for the evaluation of U4 (run it with the API embeddings of the demo library). Proposed as P-2 below |
| F-3 | The `LIMIT_REACHED` step is shown before the step of a permitted call of the same model message | BR-U3-54 sends the step when the limit update arrives, which is before the permitted calls of that message run | As designed. Proposed as P-3 below |
| F-4 | With a limit of 1 the step said "The limit of 1 steps" | `describe_limit` (detail 12) formatted the number only | **Fixed** within the design: "1 step"; the text for the limit of 10 is unchanged. A test was added to `test_steps.py`; the full suite was run again: 723 passed, checks clean |
| F-5 | 10 of the 15 suggestions of the final answers were removed, each only for naming a fiscal year such as "FY2025"; the two Walmart answers showed none | BR-U2-46 drops a suggestion with any digit; the U3 prompt says "without numbers", which the model does not apply to year labels | Not fixed (approved text of U2 and U3). Proposed as P-4 below |
| F-6 | The limit note says "10 steps" when the limit is 1 | `NOTE_LIMIT` is a fixed U2 text; the service always runs with 10, and only tests and the live check use a smaller limit | None needed |

The live check itself worked as designed: the budget was counted, no retry happened, and nothing was refused.

### Proposed changes (not applied; they need the workflow)

| No. | Proposal | Changes | Who decides |
| --- | --- | --- | --- |
| P-1 | Add to the U3 prompt: "Write a filed label without quotation marks; use double quotation marks only for words copied from a cited passage." Add to the hint of `quote_not_found`: "If the quoted words are a filed label, write them without quotation marks." Or, in U2, accept double-quoted words that equal the filed label of a cited figure | U3 business rules Sections 13 and 14.1, or U2 BR-U2-31 | Xihe Xu ("Request Changes" on U3); for the U2 option, Chengcheng Chen |
| P-2 | Add to the U3 prompt: "Do not state that the reports do not say something; list it under not_found." | U3 business rules Section 13 | Xihe Xu |
| P-3 | Send `LIMIT_REACHED` after the permitted calls of the same model message have run | BR-U3-54 | Xihe Xu |
| P-4 | Allow fiscal-year labels in suggestions, or say in the prompt "without numbers, years, or quotation marks" | U2 BR-U2-46, or U3 business rules Section 13 | Chengcheng Chen, or Xihe Xu |

---

## 7. What the Code Shows Offline and What Needs the Evaluation

The scripted tests prove the pipeline: the order of events, the budget, the roll-back, the cleaning, the log, and the check with the real tools. How well GPT-4o plans, searches, and follows the prompt over many questions is measured by the evaluation of U4; this round of 5 questions is a first sample, not a measure.

---

## 8. Not Done in U3

`README.md` is not changed (Build and Test). Nothing is committed or pushed, and U4 is not started.

---

## 9. Approvals and Open Items

| Item | State |
| --- | --- |
| U3 Functional Design | Approved by Xihe Xu, 2026-12-15T21:39:00Z |
| U3 Code Generation plan (G1) | Approved by Xihe Xu, 2026-12-15T22:09:40Z, with the instruction to execute it directly and the authorization of the live check |
| U3 Code Generation (this code) | **Waits for the final approval of Xihe Xu** |
| G2: U2 after change request UC-3 | Open. Chengcheng Chen has not approved it; no approval is recorded. U3 is built on it as the exception of Question 1 C, subject to team agreement |
| G3: UC-4 (U0 `domain.py`) | Open. Applied at the instruction of Xihe Xu; the approval of Zheng Kang, Chengcheng Chen, and Jiayi Luo is pending and not recorded |
| G4: RC-3 (FR-3.6, US-3.1 AC5) | Open. The `TOOL_FAILURE` branch follows the approved U3 design and stays "under RC-3"; `requirements.md` and `stories.md` are not changed |
| RC-1, UC-2, RC-2 | Proposed, not approved, not applied |
| P-1 to P-4 (Section 6) | Approved for their U3 part by Xihe Xu in change request UC-6 (2026-12-15T23:28:06Z) and applied in U3 (Section 10); no rule of U2 is changed |

---

## 10. Change Request UC-6 (2026-12-15)

Xihe Xu answered the approval prompt of Section 9 with "Request Changes" (audit entry of 2026-12-15T23:28:06Z). The request approved P-1 to P-4 for their U3 part and asked for an evidence check before the answer, retrieval that adapts, regression tests, and a second live check with at most 15 more model calls. The change stays inside U3. The rules are BR-U3-89 to BR-U3-97 and the revised BR-U3-54 (business rules, Section 18), and the steps are Steps 15 to 21 of the plan. No file of U0, U1, U2, or U4 was changed for it, and no rule of U2 was changed.

### 10.1 What Changed

| Change | Where | Rule |
| --- | --- | --- |
| P-1: filed labels and line-item names as plain words; double quotation marks only for words copied from a cited passage | `prompts.py`: prompt "Figures and calculations" 2 and 3; hints of `quote_not_found` and `wrong_metric` | BR-U3-89 |
| P-2: no claim that the company or the reports do not disclose or explain something; "the evidence found does not show it" and `not_found` | `prompts.py`: "What to answer" 3 and 4 | BR-U3-90 |
| P-3: `LIMIT_REACHED` after the allowed calls of the same model message; the log lists blocked calls after the calls that ran | `service.py`: `_limit_update`, `_release_limit`, `_blocked_record`, `TOOLS_NODE`, `_tool_call_ids`; release points in `_answer`, `_attempt`, `_on_update`, `_finish` | BR-U3-54 |
| P-4: suggestions without digits, fiscal-year labels, or quotation marks | `prompts.py`: "Form of the answer" | BR-U3-91 |
| The evidence is checked before the answer (metric, coverage, sources, a more precise source) | `prompts.py`: "How to work" 7 | BR-U3-92 |
| Retrieval that adapts; the financial statements and notes; a figure that does not match the question is looked for in the statements, never renamed | `prompts.py`: "How to work" 6; "Figures and calculations" 4 | BR-U3-93 |
| The cause of a difference between reports is searched by name and cited; a follow-up uses old and new evidence | `prompts.py`: "Figures and calculations" 12; "Earlier turns" | BR-U3-94 |
| Numbers written so that the check finds them: table numbers as written with the scale in words, no constants, no parentheses; a shown calculation lists its operands | `prompts.py`: "Figures and calculations" 9, 10, and 18; hint of `unsupported_number` | BR-U3-95 |
| With calls left, the retry message asks for better evidence, not only new words | `prompts.py`: `build_retry_message` | BR-U3-96 |
| The facts block of a comparison asks for a search of each year | `prompts.py`: `render_facts` | BR-U3-97 |

Tests: `tests/unit/agent/test_prompts.py` (UT-P3 updated; UT-P7 to UT-P9, 4 tests), `tests/integration/test_question_service.py` (IT-23 and IT-31 now assert the full order), and `tests/integration/test_question_service_uc6.py` (new, IT-35 to IT-43, 9 tests). The prompt holds no company, evidence ID, or value of the live check, and UT-P8 asserts it.

### 10.2 Results of the Checks (2026-12-15T23:47:38Z)

| Check | Result |
| --- | --- |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 100 files already formatted |
| `uv run mypy src` | Success: no issues found in 41 source files |
| `uv run pytest` | 736 passed (723 before UC-6, 13 new), none skipped, none xfail; total coverage 98%; `prompts.py` 100%, `service.py` 98% |

No test was deleted or skipped, and no check was weakened. IT-23 and IT-31 are stricter than before.

### 10.3 Before and After

| Problem (first live check) | Change | Offline test | Second live check |
| --- | --- | --- | --- |
| F-1: a filed label in double quotation marks failed twice with `quote_not_found`, and the correct statement was removed | P-1 | IT-37 | Solved in this question: the label was written as plain words, and the statement passed both checks |
| F-2: "the reports do not explicitly state the reason"; the split passages were not retrieved | P-2, BR-U3-94 | IT-41, UT-P7 | Not measured: the NVIDIA questions were not run |
| F-3: `LIMIT_REACHED` before the step of an allowed call | P-3 | IT-35, IT-36, IT-43; IT-23 and IT-31 stricter | Only a single blocked call occurred, and its step came last. A partly blocked message did not occur |
| F-5: 10 of 15 suggestions removed for a fiscal-year label | P-4 | IT-40, UT-P7 | Not solved: 2 of 3 suggestions named FY2025 and were removed |
| Walmart total revenue: the first check found only the filed figure and did not look for total revenues | BR-U3-93 | IT-38 | Partly. The agent read Item 8 and found the income statement, but the total it wrote failed the check, and the shown answer has no total revenues (Section 10.6, F-8) |
| FR-5.1 and BR-U3-73: the NVIDIA comparison used two look-ups and no search | BR-U3-97 | IT-41, UT-P9 | Not measured |
| A real calculation: not in the first live check | BR-U3-95 | IT-42 | Partly. Both figures were looked up in one message, and `calculate percent_of` ran with the right operands and IDs. The answer was not written: the budget guard refused the next model call |

### 10.4 The Second Live Check: Questions and Answers

The check ran on 2026-12-15 from 23:44:26Z to 23:44:51Z. It used `--max-model-calls 15` on `data/live-check` with local embeddings and model `openai.gpt-4o`, the same library as the first check, with no rebuild and no new embedding.

| Question | Outcome | Time | Model calls | Tool calls | Tokens in / out |
| --- | --- | --- | --- | --- | --- |
| What was Walmart's total revenue in FY2025? (WMT, FY2025) | Answered, after a second attempt | 20.8 s | 13 | 6 run, 4 repeated, 1 blocked; budget 10 of 10 | 131,755 / 1,012 |
| What percentage of Walmart's operating cash flow was spent on capital expenditures in FY2025? Show the calculation and cite both financial figures. (WMT, FY2025) | `MODEL_ERROR`: the budget guard of the live check refused the third model call (`BudgetUsedUp`). This was not a failure of the API | 3.0 s | 2 (a third was refused) | 3 run; budget 3 | 9,452 / 131 |
| How did NVIDIA's diluted EPS change from FY2024 to FY2025? (NVDA, FY2024 and FY2025) | Not run: the budget was used up | - | 0 | - | - |
| Why can those two EPS values not be compared directly? (follow-up) | Not run | - | 0 | - | - |

Totals: 15 model calls, 0 retries of the API client, and 1 call refused beyond the budget. Tokens: 141,207 in and 1,143 out. Over both checks, 30 of the 30 authorized calls are used, and the budget was not raised.

The answer shown for the first question:

- Sentence: "The company also filed a revenue figure of $674.538 billion under the label Revenue from Contract with Customer, Excluding Assessed Tax for FY2025." It cites WMT-FIG-REV-FY2025-R2025.
- Figure row: Revenue (filed as "Revenue from Contract with Customer, Excluding Assessed Tax"), FY2025, $674.5 billion, from the FY2025 report.
- Not found: "No supported statement on part of the question."
- Note: "The search limit of 10 steps was reached; the answer uses the evidence found so far."
- Suggestion: "How did Walmart's revenue change compared to the previous year?"

The model input of each call of the first question, in tokens: 4,601; 4,702; 9,718; 9,846; 9,949; 10,054; 10,159; 11,914; 12,042; 12,147; 12,252; 11,746; 12,625. From the third call on, the 15 passages of Item 8 are part of every call.

### 10.5 Tool Calls of the Second Live Check

| # | Question | Call | Result |
| --- | --- | --- | --- |
| 1 | Total revenue | `find_financial_data(revenue, 2025)` | ok: WMT-FIG-REV-FY2025-R2025, 674,538,000,000 USD, filed label Revenue from Contract with Customer, Excluding Assessed Tax |
| 2 | Total revenue | `read_section(Item 8, 2025)` | ok: 15 passages, among them WMT-FY2025-ITEM8-0009 (Consolidated Statements of Income) |
| 3 | Total revenue | `calculate(difference, [680985000000, 674538000000], [ITEM8-0009, FIG-REV])` | `UNSUPPORTED_OPERAND` |
| 4 | Total revenue | `calculate(difference, [680985, 674538], same sources)` | `UNSUPPORTED_OPERAND` |
| 5, 6 | Total revenue | call 3 again, twice | `REPEATED_CALL` each time (counted, not run) |
| 7 | Total revenue | `search_report(total revenues, 2025)` | ok: 5 passages of Item 7 and Note 12 |
| 8 | Total revenue | `calculate(difference, [680985000000, 674538000000], [ITEM7-0018, FIG-REV])` | `UNSUPPORTED_OPERAND` |
| 9, 10 | Total revenue | call 8 again, twice | `REPEATED_CALL` |
| 11 | Total revenue | call 8 a third time | blocked by the limit (not counted) |
| 1, 2 | Cash flow | `find_financial_data(operating_cash_flow, 2025)` and `find_financial_data(capital_expenditure, 2025)` in one message | ok: WMT-FIG-OCF-FY2025-R2025, 36,443,000,000 USD; WMT-FIG-CAPEX-FY2025-R2025, 23,783,000,000 USD |
| 3 | Cash flow | `calculate(percent_of, [23783000000, 36443000000], [CAPEX, OCF])` | ok: CALC-001 = 65.2608...% (formula: FY2025 Capital expenditure / FY2025 Net cash from operating activities x 100) |

The question asked for no difference, so calls 3 to 6 and 8 to 11 were not needed. They took 7 of the 10 counted calls, and the 11th was blocked.

### 10.6 Evidence, Financial Accuracy, and the Answer Check

| Value | Source | Reference value for acceptance | What happened |
| --- | --- | --- | --- |
| Total revenues FY2025: 680,985 (in millions) | WMT-FY2025-ITEM8-0009 | $680,985M | Found and read. Attempt 1 wrote "$680.985 billion" with the same quoted text. The check refused the sentence (`unsupported_number`) and the figure row (`unsupported_figure`); the same answer held a correct quote, "Total revenues 680,985 648,125 611,289". Attempt 2 had no calls left and left the total out. **Not shown** |
| Revenue filed as Revenue from Contract with Customer, Excluding Assessed Tax: 674,538,000,000 USD | WMT-FIG-REV-FY2025-R2025 | Net sales $674,538M | Shown with its filed label, and not called total revenue. Correct |
| Net cash from operating activities: 36,443,000,000 USD | WMT-FIG-OCF-FY2025-R2025 | $36,443M | Retrieved. Correct; not shown, because no answer was written |
| Capital expenditure (Payments to Acquire Property, Plant, and Equipment): 23,783,000,000 USD | WMT-FIG-CAPEX-FY2025-R2025 | $23,783M | Retrieved. Correct; not shown |
| Capital expenditure as a percentage of operating cash flow: 65.2608...% | CALC-001 | about 65.26% | Calculated by `calculate`. Correct; not shown |

No wrong number was shown. Answer check of the first question:

- Check 1: 2 failures, `unsupported_number` (the sentence on total revenues) and `unsupported_figure` (its row).
- Check 2: passed.
- Removed from the shown answer: 2 suggestions (`suggestion_with_claim`, for "FY2025").
- The gap topic "total revenues in FY2025" holds a year, so U2 showed the general gap line instead (BR-U2-40).

The cash-flow question reached no check. The run log and the printed output hold no API key, base URL, SEC contact, or "Bearer"; this was checked as booleans and no value was printed.

### 10.7 New Problems Found by the Second Live Check (Not Fixed)

| No. | Problem | Root cause |
| --- | --- | --- |
| F-7 | The agent called `calculate` for a difference that the question did not ask for, then sent the same refused call again four times, each refused with `REPEATED_CALL`. 7 of the 10 counted calls went to this, and the question took 13 model calls and 131,755 input tokens | Model behaviour. The prompt says to do every change with `calculate` and not to repeat a call, and the gate enforced BR-U3-69 as designed. The message of the refusal already says to change the call |
| F-8 | The agent wrote a number from a table with a converted scale ("$680.985 billion"), against BR-U3-95. With no call left, the second attempt left the total out instead of writing it as the table does | Model behaviour; the prompt rule and the hint were not followed. The second attempt had no call left because of F-7 |
| F-9 | `calculate` (U2) cannot use a number from a table whose scale stands only in the heading. "680,985" gives `INCOMPATIBLE_UNITS` (unit not known), and "680,985 million" and "680985000000" give `UNSUPPORTED_OPERAND`. Its message suggests writing the amount out in full, which it then refuses (offline probe) | A rule of U2 (quoted operands, BR-U2-37 and BR-U2-52). It limits FR-6.5 ("may be used in a calculation") for such tables |
| F-10 | A gap topic with a year was replaced by the general gap line, so the user does not see that total revenues is what is missing | The model wrote a year in the topic; BR-U2-40 works as designed |
| F-11 | 2 of 3 suggestions still named FY2025 and were removed | Model behaviour; the P-4 rule was not followed in this sample |
| F-12 | A full read of Item 8 (15 passages) stays in the thread, so every later model call of the question sent 10,000 to 12,600 input tokens | As designed: BR-U3-50 sends the tool results of the current question in full; a cost to note for U4 |

### 10.8 Proposals (Not Applied; They Need a Decision)

| No. | Proposal | Changes | Who decides |
| --- | --- | --- | --- |
| P-5 | Add to the prompt: "Calculate only what the question asks for. After `REPEATED_CALL`, do not send that call again: change it, use another source, or write the answer" | U3 business rules Section 13 | Xihe Xu |
| P-6 | Add to the hint of `unsupported_number`, when the failed sentence cites a passage: "Copy the number exactly as it stands in the passage, as in your quote, and name the scale in words". Add to the prompt: write a quoted number the same way in the sentence, in quoted_text, and in quotes | U3 business rules Sections 13 and 14.1 | Xihe Xu |
| P-7 | Add to the prompt: gap topics and suggestions name no year. Use an example such as total revenues (not total revenues in FY2025) and "What was net income in the selected fiscal year?" | U3 business rules Section 13 | Xihe Xu |
| P-8 | Let `calculate` accept a number from a table with the scale of its heading, or correct its error message | U2 business rules; RC to U2 | Chengcheng Chen |
| P-9 | A third live check to measure the NVIDIA questions, the cash-flow answer and its check, and P-5 to P-7. It needs a new budget of model calls, which only Xihe Xu can authorize | None | Xihe Xu |

*State after change request UC-7 (2026-12-16): P-5, P-6, and P-7 were approved by Xihe Xu and applied (Section 11). P-8 is Part A of change request UC-8 for the owner of U2 (Section 11.7); it is not applied. P-9 was not authorized, and no model call was made.*

### 10.9 Not Completed

- Live, not measured: the NVIDIA EPS comparison (FR-5.1, BR-U3-73, BR-U3-97), the NVIDIA follow-up on the split (BR-U3-94, P-2), the written answer and the check of the cash-flow question, and P-3 with a partly blocked message. All of them are covered offline by IT-35 to IT-43, with a scripted model.
- What the real model does with the new prompt is measured on one question only. These results do not show that the problems are solved.

### 10.10 Approvals and Open Items After UC-6

| Item | State |
| --- | --- |
| UC-6 | Requested and approved for U3 by Xihe Xu (2026-12-15T23:28:06Z); applied |
| U3 Code Generation (this code) | **Waits for the final approval of Xihe Xu** |
| G2, G3, G4 | Open, as in Section 9; nothing is recorded for the other members |
| RC-1 | Not applied; `USE_MOST_RECENT_REPORT` is `False` |
| P-5 to P-9 | Proposed, not applied |

---

## 11. Change Request UC-7 (2026-12-16)

Xihe Xu answered the approval prompt after UC-6 with "Request Changes" (audit entry of 2026-12-16T00:34:15Z, "Final U3 Optimization and Acceptance Review"). The request approved P-5, P-6, and P-7 and asked for a budget that the model is told before every request, exact IDs in the rule on repeated calls, stronger table semantics inside U3, a lower token use, a complete offline acceptance run on a read-only copy of the real local library, and a handoff to U4. It adds no product function and keeps the approved architecture. The rules are BR-U3-98 to BR-U3-110 and the revised BR-U3-9 and BR-U3-69 (business rules, Section 19), and the steps are Steps 22 to 30 of the plan.

**No paid model call was made for this change.** The 30 authorized calls were used before it. Everything in this section is measured offline or, where it says so, estimated. What the real model does with the new rules is not measured.

### 11.1 What Changed

| Change | Where | Rule |
| --- | --- | --- |
| P-5: only what the question asks for; no call to confirm a figure or to convert its scale; no second read of a section; no call again after `REPEATED_CALL` | `prompts.py` | BR-U3-107 |
| The IDs in `operand_sources` are compared exactly, so a calculation with a corrected ID runs | `middleware.py`: `call_key`, `EXACT_ARGUMENTS` | BR-U3-98 |
| The model is told the calls that are left before every model request, not once for an attempt | `middleware.py`: `AnswerAtLimitMiddleware`; `factory.py`: `build_agent(prompt=...)`; `service.py`: `_attempt` | BR-U3-99 |
| A budget that is used up shows no limit note; only a call that is asked for after it is blocked and noted | `middleware.py`; behaviour of BR-U3-10 kept | BR-U3-100 |
| A loop of repeated calls ends after two refusals in an attempt: the tools are taken out and the model answers; the log holds `repeat stop used` | `middleware.py`: `ToolGateState.repeats`, `REPEAT_STOP`; `service.py`: `REPEAT_STOP_ANOMALY` | BR-U3-101 |
| A passage is written out once in a model request; the thread and the evidence keep the full text | `middleware.py`: `drop_repeated_passages` | BR-U3-102 |
| The table guard: a number of a table named by another row, stated for another fiscal year than that of its column, or given in a scale that the heading of its table does not name, fails with `table_wrong_row`, `table_wrong_year`, or `table_wrong_scale`. It adds failures to the result of the answer check and removes none | `tables.py` (new, 539 lines); `service.py`: `_check` | BR-U3-103, BR-U3-104, BR-U3-110 |
| The five things confirmed before a table number is used; the label of a quoted table number is the label of its row | `prompts.py` | BR-U3-108 |
| P-6: a table number is written as its row writes it, with unit and scale in words; after `unsupported_number` or `unsupported_figure` the item is kept and corrected from the row | `prompts.py`: prompt and hints | BR-U3-109 |
| The retry message lists the table rows that a failed item is about, with evidence ID, column years, and scale note, and gives no number of calls | `prompts.py`: `build_retry_message`; `tables.py`: `related_rows` | BR-U3-105 |
| P-7: year numbers in gap topics, topics, and suggestions are written in words by the selection, so a gap line names what is missing and a suggestion is shown | `wording.py` (new, 101 lines); `service.py`: `_check`; `prompts.py` | BR-U3-106 |

Still five middleware in the order of BR-U3-12, one agent, four tools, no model for summaries, and 10 calls for a question. The files of U3 now have 3,898 lines (`prompts.py` 397, `middleware.py` 506, `factory.py` 83, `service.py` 998; the others as in Section 1).

New tests: `tests/unit/agent/test_tables.py` (55 tests), `tests/unit/agent/test_wording.py` (21), UT-M13 to UT-M17 and UT-P10 to UT-P13 (15), `tests/integration/test_question_service_uc7.py` (IT-44 to IT-55, 16), `tests/acceptance/` (AT-1 to AT-10, 19), and the test support `tests/fakes/statements.py`: 126 new tests.

### 11.2 Results of the Checks (2026-12-16T01:28Z, on the final tree)

| Check | Result |
| --- | --- |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 109 files already formatted |
| `uv run mypy src` | Success: no issues found in 43 source files |
| `uv run pytest` | 862 passed (736 before UC-7, 126 new), none skipped, none xfail; total coverage 99%; `tables.py`, `wording.py`, `prompts.py`, and `factory.py` 100%, `middleware.py` 99%, `service.py` 98% |

- 15 older tests asserted a text or a behaviour that this change replaces on purpose: the retry sentence with a number of calls, three hints, the repeat message, the prompt text, the facts line fixed for an attempt, and a suggestion with a year that is now shown in words. Their assertions were updated to the new behaviour. No test was deleted or skipped, and no check was made weaker; IT-16 and IT-40 still show that a suggestion with an amount is removed.
- The 19 acceptance tests need the local library, which is not in the repository. On a machine without it, pytest collects 843 tests and reports nothing as skipped (Section 11.3).
- The four checks were run twice. The first run, at 01:13Z, gave 846 passed. An offline probe then showed that a wrong scale word after a table number passed every check, so the scale rule BR-U3-110 and 16 tests were added, and the checks were run again on the final tree.
- A scan of `src/reporttrace/agent` finds no company name, ticker, amount, or evidence ID of the tests, and UT-P8 asserts it for the prompt. `USE_MOST_RECENT_REPORT` is `False`. No `type: ignore` was added in `src`. No file of U0, U1, or U2 differs from what it was before UC-7.

### 11.3 Offline Acceptance on the Real Local Library

`tests/acceptance/` runs the whole service on a copy of `data/live-check`, the library that `reporttrace-ingest` built on this machine for the live check (Walmart and NVIDIA, FY2024 and FY2025). The database and the index are copied to a temporary folder, and the copy of the database is opened read-only. The chat model is the recording fake model; the four tools, the stores, the index with the local embedding model, and the answer check of U2 are the real ones. Result: **19 passed**, with no model call and no network call. The values that the tests expect stand in the tests only.

| No. | Point of the request | Test | What it shows on the real data |
| --- | --- | --- | --- |
| 1 | Walmart FY2025 total revenues are cited and shown | AT-1 | A look-up and one read of Item 8. The filed figure keeps its filed label ($674.5 billion, net sales). Total revenues are shown as the quoted figure 680,985 from `WMT-FY2025-ITEM8-0009`, with "in millions of dollars" in the sentence and the row of the statement as a quote. No failure, 3 model calls, 2 of 10 calls |
| 2 | Walmart capital expenditure over operating cash flow, about 65.26% | AT-2 | Two look-ups in one message and a real `percent_of` calculation. The sentence states 65.26%; the figure row shows 65.3% with the formula and the two filed figures ($23.8 billion and $36.4 billion) |
| 3 | The NVIDIA stock split and its follow-up | AT-3 | The first question compares diluted EPS of two years with a look-up and a search for each year. The follow-up searches for the split, finds the note `NVDA-FY2025-I15N1-0000`, quotes "we executed a ten-for-one stock split of our common stock", and cites the figure of the first question again |
| 4 | A wrong metric and a wrong year of a table are refused | AT-4 (7 tests) | Total revenues of FY2024 (648,125), net sales (674,538), and cost of sales (511,753), each given as total revenues of FY2025, fail with `table_wrong_year` or `table_wrong_row` and with no failure of U2. They are corrected from the row in the second attempt, or never shown. Each cell passes under its own row and year |
| 4 | The unit and scale of a table number | AT-10 (2 tests) | Total revenues given as 680,985 "in thousands of dollars", or "in billions of euros", fail with `table_wrong_scale` and with no failure of U2; the second attempt writes the scale of the heading, in millions |
| 5 | The tool budget is updated | AT-5 | The facts line of three requests reads 2, 1, none, with the real tools |
| 6 | A new try after a corrected evidence ID | AT-6 | The calculation with the wrong ID returns an error; the same calculation with the corrected ID runs and is shown |
| 7 | Questions that cannot be answered | AT-7 (2 tests) | A request for advice is outside the reports. A fact that the reports do not hold gives no sentence and no number, and the gap line names it in plain words |
| 8 | A search for each year of a question about several years | AT-8 | One search for each selected year, and a growth of 5.0% calculated from the two filed figures |
| | Fewer model calls and repeated texts | AT-9 (2 tests) | A loop of repeats ends after two refusals (6 model calls, 5 of 10 calls). A passage that is already in the conversation is sent once |

A scripted model proves the service, the tools, and the checks. It does not prove that GPT-4o chooses these steps by itself.

### 11.4 Token Use

**The record.** In the second live check, one Walmart question took 13 model calls and 131,755 input tokens: 4,601 and 4,702 for the first two requests, then 9,718 to 12,625 for each later request, because the read of Item 8 (15 passages) stays in the thread. 7 of its 10 counted calls were a calculation that the question did not ask for and repeats of it.

**What UC-7 does about it.**

| Measure | Effect | Basis |
| --- | --- | --- |
| The loop is ended (BR-U3-101) | With the same behaviour of the model, the tools are out at the 7th request instead of the 12th. The first 7 requests of the record sum to 59,029 input tokens. With the longer prompt and one request of a second attempt this gives about 64,000 to 75,000 input tokens instead of 131,755, which is 43% to 51% less | **Estimate** from the record. It assumes that the model answers when its tools are out and makes no call in the second attempt |
| Only what is asked (BR-U3-107) | If the model follows the rule (a look-up, one read of the statements, the answer), the question takes 3 requests: 19,021 input tokens in the record, about 21,000 with the longer prompt | **Estimate.** Whether the model follows a prompt rule is not measured |
| The retry message gives the table rows (BR-U3-105) | The second attempt can correct a number without a new tool call and without a third look at the section | Offline: IT-49, IT-52, AT-4 |
| A passage once (BR-U3-102) | Small. Measured on the real library for a search followed by a read of the same section: 2 of 20 passages were repeats, and 2,672 of 34,594 characters of tool results were saved in each later request, about 8% | **Measured offline**, in characters |
| The loop on the real library | The scripted loop of the record ends after 6 requests with 183,033 characters of messages in all; the direct path takes 3 requests and 70,552 characters | **Measured offline**, in characters, without the tool schemas |

**What costs more.** The fixed prompt grew from 13,238 to 15,975 characters (2,737 more, about 700 tokens at four characters for a token), and it is sent with every request. The estimates above include it.

**What is not reduced.** A section that the agent read stays in every later request of the same question (BR-U3-50). Leaving it out or summarising it would cost evidence that the answer may cite, and the request ruled out a model for summaries. The facts line now changes between requests; if the provider gives a discount for a repeated prefix of a request, that discount now ends at the system message. Neither effect was measured.

### 11.5 The Findings of the Second Live Check After UC-7

| Finding | State after UC-7 | Shown by |
| --- | --- | --- |
| F-7: a calculation that was not asked for, repeated four times; 13 model calls | The prompt forbids it (BR-U3-107), and code ends the loop after two refused repeats (BR-U3-101) | Offline: UT-M15, IT-53, AT-9. Live: not measured |
| F-8: a table number written in a converted scale, then left out in the second attempt | The prompt and the hints say to keep the item and to write the number as its row writes it; the retry message puts the row in front of the model (BR-U3-105, BR-U3-109) | Offline: IT-52, AT-4. Live: not measured |
| F-9: `calculate` cannot use a table number whose scale stands only in the heading | Not solved: it is a rule of U2. Part A of change request UC-8 (Section 11.7). The prompt keeps the agent from a calculation that is not asked for | UC-8, proposed |
| F-10: a gap topic with a year became the general gap line | Solved in code: the year is written in words before the check (BR-U3-106) | UT-W1 to UT-W3, IT-40, AT-7 |
| F-11: suggestions with a year were removed | Solved in code by the same rule; a suggestion with an amount is still removed | IT-40, AT-7 |
| F-12: a whole section stays in every request of the question | Reduced only where a passage is repeated (BR-U3-102) and by fewer requests. The section itself stays, by design | Section 11.4 |
| New: the answer check cannot tell the row, the column, or the scale of a table number | Guarded in U3 for the cases that the passage decides (BR-U3-103, BR-U3-104, BR-U3-110); the complete solution is Part B of UC-8 | AT-4, AT-10; limits in Section 11.6 |

### 11.6 Limits and What Is Not Shown

- **The real model is not measured.** No model call was authorized. The prompt rules of UC-7 (BR-U3-107 to BR-U3-109) and the estimates of Section 11.4 are not confirmed with GPT-4o. The cases of the second live check that did not run (the cash-flow answer, the two NVIDIA questions) are covered offline only. A third live check (P-9) needs a new budget, which only Xihe Xu can authorize.
- **The table guard is conservative** (business rules, Section 19.3). It does not judge a passage that starts in the middle of a table and has no heading of years, a heading whose newest year is not the fiscal year of the report, a percent cell, a number written with a scale word, or a sentence that names a row with other words than its label. On the live-check library, 1,371 of 2,862 table rows stand under a heading that gives the fiscal years of their cells, and 1,881 under a note on the scale. A wrong number outside these cases can still pass, as before UC-7.
- **The scale is checked only against what the table says.** A scale that the sentence names right after a table number must stand in the note of the heading or in the label of the row (BR-U3-110). A sentence that names no scale after the number, and a table without such a note, are not judged. The unit, such as dollars or shares, is a prompt rule only.
- **A figure quoted from the column of an earlier year cannot be shown as a figure row**, because the answer check shows a quoted figure under the fiscal year of its report. The guard refuses it; the value can be stated in a sentence that names its year. Part B of UC-8 proposes the complete solution.
- **A plain gap line can read stiffly**, for example "the selected fiscal year report", because the words are put in the place of the year.
- The acceptance tests run only where the local library exists.

### 11.7 Change Request UC-8 for the Owner of U2 (Proposed, Not Applied)

**To:** Chengcheng Chen, owner of U2. **From:** Xihe Xu, owner of U3 (request of 2026-12-16T00:34:15Z, item 4). **State:** proposed on 2026-12-16; not approved; not applied; no file and no rule of U2 was changed. It includes proposal P-8 of Section 10.8.

**Part A: `calculate` and a table number whose scale stands only in the heading (P-8, finding F-9).**

- *Problem.* FR-6.5 says that a figure quoted from the report text may be used in a calculation. For a cell of a table whose unit and scale stand only in the heading, `calculate` has no form that it accepts: `680,985` gives `INCOMPATIBLE_UNITS`, because the unit is not known, and `680,985 million` and `680985000000` give `UNSUPPORTED_OPERAND`, because the passage does not write them (offline probe, Section 10.7). Its error message suggests writing the amount out in full, a form that it then refuses. In the second live check the agent sent the refused calculation again four times (finding F-7).
- *Scope.* `src/reporttrace/tools/calculate.py` and its tests; the rules on quoted operands (BR-U2-37, BR-U2-52); the description of the tool that the model reads.
- *Proposal A1 (small).* Correct the message: it names no form that is refused, says that the scale of a table heading cannot be used as an operand, and points to `find_financial_data` for a filed figure.
- *Proposal A2 (complete).* Accept an operand that is a cell of a table together with the scale note of the heading of that table in the same passage, mark the result `based_on_quoted`, and show the scale in the formula. It needs a rule for rows that the heading excludes, such as per-share data.
- *Effect on U3.* None is needed for A1. After A2 the prompt of U3 could allow a calculation with a table cell; that would be a new change of U3.

**Part B: the row and the column of a table number in the answer check.**

- *Problem.* The answer check confirms that a number of a sentence or of a quoted figure stands in a cited passage. It cannot tell in which row or column, or what the scale of the table is: `_backs_year` in `agent/checking.py` accepts every passage for every year ("a report writes about many years; code cannot tell which"), and the shown row of a quoted figure takes the fiscal year of the report, whatever its column. On the Walmart FY2025 income statement, total revenues of FY2024 (648,125), net sales (674,538), and cost of sales (511,753) each pass the check of U2 as total revenues of FY2025 (AT-4), and total revenues of 680,985 "in thousands of dollars" pass it as well (AT-10).
- *What U3 does until this is decided.* The table guard of BR-U3-103, BR-U3-104, and BR-U3-110, outside the answer check, for the cases that the passage decides. It only adds failures.
- *Scope.* `src/reporttrace/agent/checking.py`; for B2 also `src/reporttrace/agent/answer_schema.py`; the U2 business rules and tests.
- *Proposal B1.* Move the check of the row and the column into the answer check, with the reasons `table_wrong_row`, `table_wrong_year`, and `table_wrong_scale` as reasons of U2. U2 may take over `agent/tables.py` or write its own reader. U3 then removes its guard.
- *Proposal B2.* Let a quoted figure carry the fiscal year of its column, as an optional field of the figure in the answer schema, and show the figure row under that year when the passage confirms it. A cell of an earlier year could then be shown as a figure.
- *Proposal B3 (larger, with U1).* Keep the rows and the columns of a table when a report is split, so that no text has to be read again. This also needs Zheng Kang.
- *Risk.* A reader of table text can be unsure. The rule of the guard should stay: say nothing when the passage does not decide.
- *Decision needed.* Chengcheng Chen for A and B; Zheng Kang as well for B3. B2 changes the answer schema, which the prompt of U3 describes, so U3 would follow with a change of its own.

### 11.8 U4 Integration Handoff

Written for Jiayi Luo, owner of U4. The interface is Section 4 of the U3 `domain-entities.md`; UC-6 and UC-7 did not change it. The code that builds the service is in Section 2 above.

**Building the service (once for the process).**

| Dependency | How to get it | Note |
| --- | --- | --- |
| `model` | `build_chat_model(settings)` | Needs the key of the AI service in `.env`. The default model is `settings.llm_model` |
| `index` | `PassageIndex(settings.chroma_dir, build_embeddings(settings))` | The same embeddings as the ingestion used |
| `passages`, `figures`, `companies` | `PassageStore`, `FigureStore`, `CompanyStore` on `open_library(settings.library_path, read_only=True)` | The read-only connection may be used from several threads |
| `checkpointer` | `new_checkpointer()` | Not a plain `InMemorySaver()` (Section 2). The same object goes to the registry and to the service |
| `registry` | `ConversationRegistry(checkpointer)` | Conversations live in memory: a restart ends them |
| `run_log` | `RunLogWriter(settings.logs_dir, secrets=[...])` | Give it the key, the base URL, and the SEC contact string, so that they are scrubbed from every log line |

**Calling it.**

- `ask(QuestionRequest(question, selection, conversation_id))` returns an iterator. It yields a `StepEvent` as each step starts and then exactly one `AnswerEvent` or `ErrorEvent`. It is synchronous: call it from a worker thread and pass each event on as it comes. It raises for no question.
- `clear(conversation_id)` ends a conversation; an unknown ID does nothing. A question that is running for it ends with `CONVERSATION_CLOSED`.
- Closing the iterator before the final event cancels the question: it is rolled back, logged as cancelled, and its conversation is released. Do this when the page disconnects.

**Input.** `QuestionRequest.question` has 1 to 1,000 characters after stripping. `Selection(ticker, fiscal_years)` is one company and one to three fiscal years; it raises `ValueError` for anything else, so build it from the choice of the user before `ask`. `conversation_id` is `None` for a first question.

**Events.**

| Event | Fields | What U4 does |
| --- | --- | --- |
| `StepEvent` | `conversation_id`, `step` (`index`, `kind`, `description`, `fiscal_year`, `elapsed_ms`) | Show `description` as it is; it is plain English. The kinds are `search`, `read_section`, `figure_lookup`, `calculation`, `tool_error`, `limit_reached`, `second_attempt`, and `answer_check` |
| `AnswerEvent` | `conversation_id`, `selection`, `answer` (`CheckedAnswer`), `steps`, `limit_reached` | Show the checked answer. Keep `conversation_id` for the next question |
| `ErrorEvent` | `conversation_id` (may be `None`), `code`, `message`, `steps` | Show `message` as it is, as an error and not as an answer, with the steps done so far. It holds no exception text |

The codes are `MODEL_ERROR`, `ANSWER_FORMAT_ERROR`, `LIBRARY_FAULT`, `TOOL_FAILURE`, `CONVERSATION_BUSY`, `CONVERSATION_CLOSED`, `INVALID_QUESTION`, and `INTERNAL_ERROR`. After an error the question is rolled back, so nothing of it stays in the conversation. Send the `conversation_id` of the error event with the next question; an ID that no longer exists starts a new conversation.

**The checked answer.** `CheckedAnswer` holds `sentences` (`text`, `citations`, `topic`), `figures`, `quotes` (`text`, `evidence_id`, `fiscal_year`, `topic`), `comparison` (`aspect`, `status`, `cells` by fiscal year), `gaps`, `notes`, `scope` (`answered`, `outside_reports`, or `other_company`), and `suggestions`. It holds only text that passed the check. Show `notes` and `gaps` whenever they are there: they tell the user what could not be supported. An answer can have no sentences at all.

**Figures.** U4 shows a `FigureRow` as it comes and never converts, rounds, or recalculates a value.

| Row | How to tell | What to show |
| --- | --- | --- |
| Filed figure | `source_id` is a figure ID, `quoted` is false, no `formula` | `label` (it carries the filed label), `fiscal_year`, `display_value`; `source_report` when it differs from `fiscal_year`, because a later report filed this value (FR-6.2) |
| Calculation | `source_id` is `CALC-nnn`, `formula` is set | `display_value` with the `formula`; when `based_on_quoted` is true, say that it uses a number quoted from the report text |
| Quoted figure | `quoted` is true, `unit` is empty, `source_id` is an evidence ID | `display_value` exactly as written, for example `680,985`, marked as quoted from the report text (FR-6.5). Add no currency sign and no scale: the sentence of the answer gives the unit and the scale in words |

**Evidence cards.** A citation is a figure ID, a calculation ID, or an evidence ID (the patterns are in `domain.py`). For an evidence ID the card shows the passage from `PassageStore.get`, with the words of a `QuoteItem` highlighted. The answer check compares a quote after it unifies quotation marks and dashes and collapses white space, with the case kept, so highlight in the same way; a quote may be a row of a table. For a figure ID the card shows the filed label, the value, the unit, the period, and the link to the filing from `FigureStore.get` (FR-7.2 to FR-7.5).

**Conversation and selection.**

- Send `None` first, then always the `conversation_id` of the last final event. It differs from the one sent after a change of selection, after `clear`, and after a restart of the backend.
- One conversation belongs to one selection. A request with another company or other years starts a new conversation by itself and takes no evidence with it. Call `clear` when the user presses the clear button.
- One question at a time for a conversation: a second one gets `CONVERSATION_BUSY`, and the running question goes on. Do not send a new question before the final event.

**Limits and open items that U4 must know.**

- **Cost and time.** One question can take up to 10 tool calls and two attempts. The one question measured live after UC-6 took 13 requests and 131,755 input tokens; the questions of the first live check took 1.5 to 11.2 seconds (Section 5). Plan the evaluation of U4 with this in mind, and show the steps while the user waits.
- **No live result after UC-6 and UC-7.** The quality of the answers of the real model is for the evaluation of U4 to measure (Section 7).
- **The approved figure rule is in force.** `USE_MOST_RECENT_REPORT` is `False`; RC-1 is not applied. A figure row can show a value that a later report restates; `source_report` and the notes say so.
- **Open approvals.** G2 (U2 after UC-3), G3 (UC-4 in `domain.py`, which U4 imports), and G4 (RC-3, the `TOOL_FAILURE` branch) are open. UC-8 is proposed. If one of them is refused, the types or the errors that U4 handles can change.
- **The log.** One JSON line for each request in `{data_dir}/logs/runs-YYYY-MM-DD.jsonl`, with the steps, the calls, the check results, the tokens, and the anomalies. It is the source for the evaluation. It holds the question and the answer, so it stays local.
- **Tests.** `tests/fakes/question_service.py` has `make_service`, which builds the service on a test library with a scripted model; U4 can use it for its own offline tests. The acceptance tests need the local library and are not collected without it.

### 11.9 Approvals and Open Items After UC-7

| Item | State |
| --- | --- |
| UC-7 | Requested by Xihe Xu (2026-12-16T00:34:15Z); applied inside U3 |
| U3 Code Generation (this code) | **Waits for the final approval of Xihe Xu** |
| G2: U2 after change request UC-3 | Open. No approval of Chengcheng Chen is recorded |
| G3: UC-4 (U0 `domain.py`) | Open. The approval of Zheng Kang, Chengcheng Chen, and Jiayi Luo is pending and not recorded |
| G4: RC-3 (FR-3.6, US-3.1 AC5) | Open. A decision of the team; `requirements.md` and `stories.md` are not changed |
| UC-8 (Section 11.7) | Proposed to Chengcheng Chen; not approved; not applied |
| RC-1, UC-2, RC-2 | Proposed; not approved; not applied |
| P-5, P-6, P-7 | Approved by Xihe Xu in UC-7 and applied |
| P-8 | Part A of UC-8; not applied |
| P-9 (a third live check) | Not authorized; no model call was made |
| U4 | Not started |

Nothing is committed or pushed.

---

## 12. Approval of the U3 Code Generation (2026-12-16)

Xihe Xu, the owner of U3, approved the U3 Code Generation on 2026-12-16T02:05:05Z, for the code as changed by UC-6 and UC-7. The complete text of the approval is in `aidlc-docs/audit.md` (entry of that time). The behaviour of the real model after UC-7 is left to the evaluation (Sections 11.4 and 11.6): this approval does not state that it was measured.

| Item | State on 2026-12-16 |
| --- | --- |
| U3 Code Generation | **Approved by Xihe Xu, 2026-12-16T02:05:05Z** |
| G2: U2 after change request UC-3 | Open. No approval of Chengcheng Chen is recorded |
| G3: UC-4 (U0 `domain.py`) | Open. The approval of Zheng Kang, Chengcheng Chen, and Jiayi Luo is pending and not recorded |
| G4: RC-3 (FR-3.6, US-3.1 AC5) | Open. A decision of the team |
| UC-8 (Section 11.7) | Proposed to Chengcheng Chen; not approved; not applied |
| RC-1, UC-2, RC-2 | Proposed; not approved; not applied |
| P-9 (a third live check) | Not authorized. No budget of model calls was raised |
| Commit and push | Not done |

**The owner of U4.** In the same message Xihe Xu stated that Xihe Xu takes over all of U4 (C11 to C14). Section 11.8 was written for Jiayi Luo, the owner of U4 in the approved `unit-of-work.md`; its content holds for whoever builds U4. The change of the owner is recorded in `unit-of-work.md` as a note, and the confirmation of Jiayi Luo and of the team is not on record (open item G5 of the U4 Functional Design plan).

The known limits of U3 (Section 11.6, and Section 19.3 of the business rules) are unchanged by the approval.
