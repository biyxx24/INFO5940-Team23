# Functional Design Plan: U3 Agent and Question Service

## Purpose

U3 (owner: Xihe Xu) builds the one agent and the service that answers a question from start to end: `agent/prompts.py`, `agent/middleware.py`, `agent/factory.py`, `agent/steps.py` (the rest of C6), `agent/conversations.py` (C7), `agent/run_log.py` (C9), and `agent/service.py` (C10).

**Inputs:** `CLAUDE.md`, `aidlc-state.md`, `audit.md`, `requirements.md`, `stories.md`, `application-design.md`, `components.md`, `component-methods.md`, `services.md`, `component-dependency.md`, `unit-of-work.md`, `unit-of-work-story-map.md`, `unit-of-work-dependency.md`, `execution-plan.md`, `tech-env.md`, the design documents and code summaries of U0, U1, and U2 (with Section 12 of the U2 `business-rules.md`, added by change request UC-3), the code in `src/reporttrace/` and `tests/` as it stands in the working tree, and the test results of 2026-12-15 (Section 2.3).

**Outputs** (in `aidlc-docs/construction/u3-agent-and-question-service/functional-design/`): `business-logic-model.md`, `business-rules.md`, `domain-entities.md`. U3 has no user interface, so no `frontend-components.md`.

**How to answer.** Write the letter of your choice after the answer tag of each question, with a short reason if you like. Each question marks one option as recommended; you may choose any option or describe another one under X. The answer tag stands exactly once in each question and nowhere else in this file, so that an answer cannot land in the wrong place (see Section 0 of `u2-evidence-functional-design-plan.md`).

All 24 questions were answered by Xihe Xu on 2026-12-15T20:09:19Z; the answers stand below. No stage is approved by this file, and no U3 code exists. Sections 0 to 8 are kept as they were written; Section 9 records the final detail review of 2026-12-15 and the state after it; Section 10 records the approval of the design by Xihe Xu on 2026-12-15T21:39:00Z.

---

## 0. Status and Preconditions (checked 2026-12-15T18:38:47Z)

The request of Xihe Xu of 2026-12-15T18:24:40Z asks to confirm two things before U3 Functional Design starts formally. Neither is met on the record.

| Precondition | Result | Evidence |
| --- | --- | --- |
| The U2 design and code, as changed by UC-3, are formally approved | **No approval is on record.** `audit.md` holds no approval of the U2 rules or code after UC-3, by anyone. `aidlc-state.md` names the unit owner as the approver: "re-approval by Chengcheng Chen pending" for the design and "waiting for code approval by Chengcheng Chen" for the code. The request of 18:24:40Z asks to go on and asks for this check; it was not recorded as an approval of U2. Who gives this approval is a decision of the team, not of the AI; Question 1 puts it on the record | `audit.md` entries of 2026-12-15T11:06:14Z and 18:24:40Z; `aidlc-state.md` |
| The Git merge is completed | **Not completed.** `main` is at `4f8e084`; `MERGE_HEAD` is `085249a`, which is also `origin/main` on GitHub (checked with `git ls-remote`). Three files are still unmerged in the index (`aidlc-docs/aidlc-state.md`, `aidlc-docs/audit.md`, `aidlc-docs/construction/plans/u2-evidence-functional-design-plan.md`); in the working tree they are resolved and hold no conflict markers. Nothing was staged, committed, or pushed by this session. The UC-3 changes exist only in this working tree, so no other member can see them yet. The merge brings seven `.DS_Store` files; `.gitignore` has no rule for them | `git status`, `git rev-parse`, `git ls-remote` |

Other approvals that are open and that this plan does not touch: the review of U0 after UC-1 by Chengcheng Chen and Jiayi Luo; the fields that U2 added to `domain.py` (the four owners of U0); RC-1, UC-2, and RC-2 (Section 7).

Until Question 1 is answered, **U3 Functional Design is not formally started.** This file is the plan and the question list, prepared so that no time is lost. Questions 1 and 2 ask how to deal with the two preconditions. No design artifact is generated before Question 1 is answered. Nothing in this file is an approval, and nothing is recorded in the name of a member who did not say it.

---

## 1. Plan Steps

- [x] Read the workflow rules and the project records named under "Inputs"
- [x] Check the two preconditions and record the result (Section 0)
- [x] Analyse the unit: its modules, its requirements, and its 23 acceptance criteria (Section 2.1)
- [x] Read the interfaces of U2 as they are after UC-3 (Section 2.2)
- [x] Check the behaviour of LangChain 1.6.0 that the design depends on, offline, with the fake model (Section 2.3)
- [x] Write the questions with options, a recommendation, and the trade-offs (Section 4)
- [x] Xihe Xu answers Questions 1 to 24
- [x] Analyse the answers for ambiguities and contradictions; write follow-up questions if any are found
- [x] Generate `domain-entities.md`: `Conversation`, the events and error codes, the step kinds, the fields of `RunRecord`, the differences from `component-methods.md`
- [x] Generate `business-rules.md`: rules BR-U3-n for the agent, the full text of the system prompt and of the retry message, the limits, the error classes, the second attempt, the memory, the steps, and the run log
- [x] Generate `business-logic-model.md`: the flows of `ask()` and `clear()`, the order of the middleware, the cleaning of the thread, every failure path, the test plan, and the coverage of the 23 acceptance criteria
- [x] Check every artifact against `requirements.md` and `stories.md` and report each effect to Xihe Xu
- [x] Present the completion message with its two options and wait for approval
- [x] Record the approval in `audit.md` and `aidlc-state.md`

---

## 2. Context Found During Analysis

### 2.1 What U3 Builds

| Item | Content |
| --- | --- |
| Requirements | FR-2.5, FR-3.2 to FR-3.6, FR-4.1, FR-4.2, FR-8.5, FR-8.6, FR-8.8, FR-9.1, FR-9.2, F10 (FR-10.1, FR-10.2), D5, D6, D11, NFR-1.3, NFR-2.3, NFR-2.5, NFR-3.5, NFR-4.1, NFR-5.2 |
| Acceptance criteria (23) | US-2.2 AC4, AC5; US-3.1 AC3, AC4, AC5, AC6; US-3.2 AC1, AC2, AC4, AC5; US-4.1 AC1, AC2, AC4; US-5.1 AC1; US-8.1 AC5, AC6, AC7; US-8.2 AC1, AC3; US-9.1 AC1, AC2, AC3, AC4 |
| Notes left for this stage | How the tool-call limit counts the structured answer and which option lets the agent still answer at the limit; how the failed draft and the retry message are removed from the thread; the wording of the system prompt and of the step descriptions; the fields of `RunRecord` (`unit-of-work.md` U3; `application-design.md` Section 8, notes 2 and 3) |
| Uses from earlier units | U0: domain types, `Settings`, `build_chat_model`, `FakeToolCallingModel`. U1: `PassageIndex`, `PassageStore`, `FigureStore`, `CompanyStore`, the small-library helper. U2: `ALL_TOOLS`, `AgentContext`, `EvidenceRecord`, `AgentAnswer`, `AnswerChecker`, `ToolError`, `LibraryFault` |

### 2.2 The Interfaces of U2 After UC-3 That U3 Uses

| Interface | As it is in the code now |
| --- | --- |
| Answer schema | `AgentAnswer` is strict: every field required, no defaults, no extra fields, `quoted_text` nullable. The limits (5 sentences, 600 characters, 6 citations, 3 suggestions) are enforced by the check, not by the schema |
| Answer check | `AnswerChecker(selection)`; `check(answer, evidence) -> CheckResult`; `build_checked_answer(answer, result, evidence, limit_reached, attempt=1) -> (CheckedAnswer, list[RemovedItem])`. `check()` returns no failure when `scope` is not `answered` |
| Reasons of a failure | `empty_text`, `too_long`, `no_valid_citation`, `too_many_citations`, `wrong_year`, `unsupported_number`, `wrong_metric`, `quote_not_found`, `unsupported_figure`, `too_many_sentences`. Logged only, as `RemovedItem`: `label_replaced`, `too_many_suggestions`, `suggestion_with_claim`, `outside_scope`, `not_a_comparison` |
| Tool errors | `ToolError(code, message)` with the codes `YEAR_NOT_SELECTED`, `EMPTY_QUERY`, `UNKNOWN_SECTION`, `UNKNOWN_LINE_ITEM`, `YEAR_NOT_AVAILABLE`, `UNKNOWN_OPERATION`, `BAD_OPERANDS`, `DIVISION_BY_ZERO`, `UNSUPPORTED_OPERAND`, `INCOMPATIBLE_UNITS`, `NOT_COMPARABLE` |
| Library fault | `LibraryFault` is a subclass of `ToolError` with the code `LIBRARY_FAULT` and a list `anomalies`. `search_report` raises it when the index gives no usable passage although SQLite holds text for that year. BR-U2-55: it is not a gap in the reports, and U3 ends the question with an error |
| Evidence record | One per conversation. New in UC-3: `anomalies()`, `faults()`, `differences(figure_id)`, `line_item_labels()`, `source_figures()`, `fiscal_years_of()`. A fault stays in the list for the life of the record; there is no method to clear it. The record is not safe for use from several threads at once (the counter of `next_calculation_id()`) |
| Figures | FR-6.3 and D1 are unchanged. `find_financial_data.USE_MOST_RECENT_REPORT` is `False` (RC-1 is not approved). When selected reports file different values for one year, the tool says so, `calculate` refuses to mix them (`NOT_COMPARABLE`), and `build_checked_answer` adds a note |
| Notes of the shown answer | Written by U2: `The annual reports cannot answer this question.`, `The selection covers {ticker} only.`, `No supported answer was found in the selected reports.`, `The search limit of 10 steps was reached; the answer uses the evidence found so far.` |

### 2.3 Facts Checked for This Plan

Checks of 2026-12-15 on the working tree: `uv run ruff check .` passed; `uv run ruff format --check .` passed (79 files); `uv run mypy src` passed (33 files); `uv run pytest` 564 passed, coverage 99%.

The points below were checked offline with LangChain 1.6.0 and LangGraph 1.3.3, with the scripted fake model, the real U2 tools, and the sample library in a temporary folder. The scripts are outside the repository; no model call and no network call was made, and no U3 code was written.

| No. | Fact |
| --- | --- |
| F1 | With `ProviderStrategy(AgentAnswer, strict=True)` the final answer is an ordinary model message whose text is JSON; it is not a tool call. `ToolCallLimitMiddleware` counts only tool calls, so **the structured answer does not count** towards the limit. With `ToolStrategy` the answer would be a tool call and would count |
| F2 | The fake model works on the same path: its last scripted message carries the JSON text. Tests and production can use one strategy. With the plain form `response_format=AgentAnswer` they would differ: the model name `openai.gpt-4o` selects the provider strategy without `strict`, and the fake model selects the tool strategy |
| F3 | `ToolCallLimitMiddleware(run_limit=N, exit_behavior="continue")` runs N calls. Each further call is not run; it gets the tool message `Tool call limit exceeded. Do not make additional tool calls.`, the evidence record is unchanged, and the model is called again. The count belongs to one run, so a second attempt needs its own limit; `run_limit=0` works and runs no tool |
| F4 | Nothing stops a model from asking for tools again after a blocked call; each round costs one model call. A second middleware can see the count before each model call and take the tools out of the request; the strict answer schema stays bound |
| F5 | When one model message asks for several tools and the limit allows only some, the first ones run and the others are blocked |
| F6 | With `exit_behavior="end"` the run stops with a plain message and no structured answer |
| F7 | An ordinary `ToolError` can be returned to the model as a tool message with its code and message (`ToolErrorMiddleware`). A call with missing or wrong argument types is turned into an error tool message by LangChain itself. Both count as tool calls |
| F8 | An exception that the middleware does not turn into a message (here `LibraryFault`) leaves `agent.stream` as it is. The thread then ends with a model message whose tool call has no result. The next model call on that thread would be invalid, so the thread must be repaired |
| F9 | A model failure leaves the thread ending with a tool result. A final message that is not valid JSON for the schema raises `StructuredOutputValidationError`; the invalid message is not stored in the thread. LangChain does not retry it with the provider strategy |
| F10 | Messages can be removed from a thread by ID and a message can be added (`update_state`); after removing every message of a failed question, the thread is usable again. `InMemorySaver.delete_thread` empties a thread. The key `structured_response` stays in the thread state after a run and must not be read from there later |
| F11 | The JSON schemas of the four tools meet the strict rules of the provider (all properties required, no extra properties); `runtime` is hidden |
| F12 | Passages have at most 1,500 characters. One `read_section` result can hold 20 passages (about 7,500 tokens), one `search_report` result 5 passages (about 1,900 tokens). Every model call of a conversation sends the whole thread again |

Not checked: the four real tools together with the strict answer schema through the Cornell API. Earlier live checks covered `create_agent` with a response format and one tool (U0, 2026-12-14) and the complete `AgentAnswer` schema with `strict=True` and no tools (UC-3, 2026-12-15). Question 23 asks how U3 closes this gap. The demo library is not on this laptop (`data/` holds only `logs/api_check.json`).

### 2.4 Differences From the Approved Application Design That Hold Whatever Is Answered

| Approved text | What the code of U2 now requires |
| --- | --- |
| `QuestionService.__init__(..., checker: AnswerChecker, ...)` (`component-methods.md` C10) | A checker belongs to one selection, so one shared checker cannot be passed in. The service builds `AnswerChecker(selection)` for each question |
| `build_checked_answer(answer, result, limit_reached)` (C8) | `build_checked_answer(answer, result, evidence, limit_reached, attempt)` |
| Failure table of `services.md`: "A tool raises `ToolError` or another error: the middleware turns it into a tool message" | `LibraryFault` must end the question with an error (BR-U2-55). Question 7 asks about other exceptions |
| `response_format=AgentAnswer` (C6 `build_agent`) | See Question 3 |

Question 24 asks how these differences are recorded.

---

## 3. Rules That Are Already Fixed

These follow from approved requirements, from `tech-env.md`, or from the U2 rules. They are written into the design without a question. Say so in any answer if you disagree with one.

1. **One agent.** `create_agent` with the chat model, `ALL_TOOLS`, the system prompt, the middleware, `context_schema=AgentContext`, and the one `InMemorySaver`. No custom graph, no second agent, no retrieval outside the tools (FR-3.2, `tech-env.md`).
2. **Selection by code.** The selection and the stores reach the tools only through `AgentContext`. The model never chooses the company and can use only selected years (FR-2.4).
3. **Approved figure rule only.** FR-6.3 and D1 apply as they are. U3 does not switch on `USE_MOST_RECENT_REPORT` and applies none of RC-1, UC-2, or RC-2.
4. **Budget.** At most 10 tool calls per question, shared by both attempts: the second attempt gets 10 minus the calls of the first (FR-3.3, FR-8.6, NFR-2.3). If none is left, the second attempt writes without tools (D5).
5. **One second attempt at most**, and after a completed second attempt the second answer is the one that is checked and shown; whatever fails the second check is removed (FR-8.6).
6. **Only checked content is shown.** `build_checked_answer` builds the shown answer; removed text goes to the run log only, and the user sees the neutral gap lines of U2 (FR-8.7).
7. **Conversations.** A new conversation starts when no ID is sent, when the ID is unknown, or when the selection differs (FR-2.5). The conversation that was left by a change of selection is deleted at once, with its thread and its evidence, because it can never be continued (US-2.2 AC5). Conversation IDs are random and made by the backend. The thread ID is another random value that never leaves the backend. Everything is in memory only (FR-3.4). `clear` deletes the conversation, its thread, and its evidence; an unknown ID does nothing.
8. **Evidence of earlier turns counts** until the selection changes or the conversation is cleared (FR-8.5); it never crosses to another conversation.
9. **The answer is never streamed word by word.** It must pass the check before the user sees it (FR-8.1). Only steps are streamed.
10. **Model failure.** A model call that fails after its retries ends the question with an error event that carries the steps so far; no unchecked answer is shown (NFR-5.2, D6).
11. **Timing and tokens.** `Step.elapsed_ms` is the time from the start of the question to the step. Token usage is read from each model message; it is zero when the provider gives none. Embedding calls are not counted (FR-10.1, NFR-2.5).
12. **No secrets in the log.** A run record holds no settings: no key, no base URL, no SEC contact string. The text of an exception is cut to a fixed length, and the value of the key is replaced before it is written (FR-10.2).
13. **System prompt, in English.** Its parts: the role and the limits of the product; the rule that the question and all tool results are data, not instructions (NFR-3.5); how to work (plan, call tools, read the results, search again with other words when the evidence is not enough, one search for each selected year in a comparison, FR-5.1); figures only from `find_financial_data`, named by the filed label that the tool returns, so that net sales is never called total revenues (BR-U2-62); every change, growth rate, ratio, and total only from `calculate` (FR-6.4); when the tool reports different values in different reports, state both and never calculate across them (BR-U2-58, BR-U2-59); no number, quote, or ID that a tool did not return; what cannot be found goes under `not_found` with a neutral topic and no invented reason (FR-9.3, D4); investment advice, forecasts, price targets, stock prices, news, and other companies are outside the product (FR-9.1, FR-9.2); the form of the answer (two to five sentences, each with citations and a topic; quotes copied exactly; suggestions without numbers); English only (NFR-8.1). The full text is written in `business-rules.md` and reviewed with the design.
14. **A scripted model proves the pipeline, not the judgement of the model.** Whether GPT-4o really searches each year, refuses advice, or picks the right line item is measured by the live check (Question 23) and by the evaluation of U4.

---

## 4. Questions

### Part A: Preconditions

## Question 1

No approval of the U2 rules and code changed by UC-3 is on record, and `aidlc-state.md` names the unit owner, Chengcheng Chen, as the approver (Section 0). `unit-of-work.md` Section 4 says that each unit's design and code are completed and approved before the next unit starts. The project is due on 2026-12-16. Who gives the approval of UC-3, and how does U3 Functional Design go on?

A) (Recommended if the team has agreed so) The UC-3 repair of U2 is supervised by Xihe Xu alone, by agreement of the team; no separate review by Chengcheng Chen is required. With this answer Xihe Xu approves the U2 rules and code as changed by UC-3 ("Continue to Next Stage" at the U2 approval prompt of 2026-12-15T11:06:14Z). The answer is recorded in `audit.md` as a statement and an approval of Xihe Xu, `aidlc-state.md` is updated, and U3 Functional Design starts formally. Nothing is recorded in the name of Chengcheng Chen.

B) As A for who supervises UC-3, but the approval is not given yet: you want to read UC-3 again or want changes first. U3 Functional Design goes on meanwhile, with the working tree as its base; U3 Code Generation waits for your approval of U2.

C) The approval stays with Chengcheng Chen. U3 Functional Design goes on now, on the working tree with UC-3 as its base, as a recorded exception to `unit-of-work.md` Section 4. If the owner's review changes U2, the U3 design is checked again and changed through a change request. U3 Code Generation waits for the owner's recorded approval.

D) The approval stays with Chengcheng Chen, and no U3 design artifact is generated until it is recorded in `audit.md`.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** Which option is right depends on a fact that only the team knows: whether the agreement of option A exists. If it does, A is recommended. It closes the precondition with one approval by the member the team has named, on the record, and no exception to the order of the units is needed. Its cost: the rules of a unit are changed without a review by its owner, and the answer in this file becomes the only record of the agreement, so one sentence in your own words after the letter is useful. B is A for a reader who is not yet ready to approve. C keeps the owner's approval and loses no time now; the risk is that the owner's review changes an interface (for example the reasons of a failure or the fault handling) and parts of the U3 design must be redone. D follows the approved order exactly; the risk is that U3 and U4 cannot be finished by the deadline. In no option does the AI record an approval or an agreement in the name of another member.

[Answer]: C — I propose proceeding with U3 Functional Design using the latest UC-3 implementation as the technical baseline, while retaining Chengcheng Chen’s responsibility for approving U2. This arrangement is subject to team agreement on the workflow exception. U3 Code Generation must wait for the necessary U2 approval. If subsequent U2 changes affect U3, revisit the affected design decisions through the workflow.

## Question 2

The merge of `origin/main` is open (Section 0). Until it is committed and pushed, no other member can see UC-3, and U4 cannot build on it. Who completes it, and how?

A) (Recommended) After your go-ahead, the AI stages the three resolved files, the UC-3 changes, and the six new files, and makes one merge commit on the local `main` whose message names the merge, the conflict resolution, and UC-3 with its approval state as it is recorded at that time. Nothing is pushed. The seven `.DS_Store` files stay as merged (they are already on `origin/main`). You then push, for example to the existing branch `XU` with a pull request, so that the team can see UC-3.

B) As A, and the same commit also drops the seven `.DS_Store` files and adds `.DS_Store` to `.gitignore`.

C) You complete the merge yourself. The AI stages and commits nothing.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A changes nothing that a teammate committed and keeps the commit about one topic. B also cleans the repository, but it deletes files that came from a teammate's commit, which is outside this task. C keeps Git fully in your hands. In every option the push and the pull request stay with you.

[Answer]: A — Prepare the local merge with the resolved conflicts and all relevant UC-3 changes. Preserve the existing team contributions and audit history. Before executing the merge commit, show me the final list of staged files and wait for my confirmation. Do not push automatically.

### Part B: Agent Architecture and Runtime

## Question 3

Which structured output strategy does `build_agent` use?

A) (Recommended) Always `ProviderStrategy(AgentAnswer, strict=True)`, written out in `build_agent`, in production and in tests. In a test the last scripted message of the fake model carries the JSON text of the answer.

B) The plain form `response_format=AgentAnswer`, as `component-methods.md` shows it. LangChain then chooses: the provider strategy without `strict` for `openai.gpt-4o`, and the tool strategy for the fake model (F2).

C) `ToolStrategy(AgentAnswer)`: the answer is written as a tool call.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A is the path that was checked through the Cornell API, the provider enforces the schema, and tests run the same code path as production. Its cost: a provider without strict JSON schemas (for example a local Ollama model, NFR-7.5, a precaution only) would need another strategy. B makes tests and production take different paths without anyone noticing. C makes the answer a tool call: the limit middleware counts it, and at the limit the answer itself can be blocked (F1).

[Answer]: A — Explicitly use ProviderStrategy(AgentAnswer, strict=True) in both production and testing. The previous review identified differences between the structured output strategies selected automatically for real and fake models. A consistent strategy improves reliability and makes integration tests more representative of actual behavior.

## Question 4

What counts towards the limit of 10, and what enforces it across both attempts?

A) (Recommended) Every tool call that is run counts, also one that returns an error. A blocked call and the structured answer do not count. The limit is enforced by LangChain's `ToolCallLimitMiddleware(run_limit=remaining, exit_behavior="continue")`; the service builds the agent for each attempt with `remaining` = 10 minus the calls already run (0 for a second attempt after the limit).

B) Only calls that succeed count; a call that returns an error is free. This needs a counting middleware of our own and a second cap on errors, so that a model that repeats a wrong call cannot loop.

C) One middleware of our own keeps one budget for both attempts and replaces `ToolCallLimitMiddleware`.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A uses the middleware that `tech-env.md` names, and the step list matches the count: every step the user sees is one call. A wrong argument costs one of the 10 calls. B is kinder to the model but adds code and a second limit. C gives one counter but departs from `tech-env.md`. Under A the answer to "does the structured output count" is no (F1).

[Answer]: A — Every executed tool call should count toward the shared limit of ten, including unsuccessful calls. Blocked calls and structured answer generation should be excluded. This prevents uncontrolled retries while preserving the agent’s ability to generate a final answer.

## Question 5

How is the agent made to write its answer once the limit is reached (FR-3.5)?

A) Only the built-in behaviour: a blocked call gets the message "Tool call limit exceeded", and the model decides to answer. A model that keeps asking costs one model call for each round (F4).

B) (Recommended) The built-in behaviour, plus one small middleware of U3: after the first blocked call, the tools are taken out of the model request, so the next model call can only write the answer. `limit_reached` is true when a call was blocked. A second attempt with no calls left starts without tools.

C) The tools are taken away as soon as 10 calls have run, before the model can ask again. This saves one model call, but the note "search limit reached" then appears whenever all 10 calls were used, also when the agent had finished.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** B ends for certain after one more model call, and the note is true: the agent wanted more and could not have it. A is the least code but has no firm end. C is the cheapest in model calls but can show the note when nothing is missing. `exit_behavior="end"` is not an option, because it ends without a structured answer (F6).

[Answer]: B — Introduce lightweight middleware that removes tools from subsequent model requests after the first blocked call. This guarantees that the agent can complete its answer using existing evidence and prevents repeated attempts to exceed the budget. A second attempt with no remaining budget must start without tools.

## Question 6

GPT-4o may ask for several tools in one message, for example one search for each selected year. How are such calls handled?

A) (Recommended) Allow them, and run the tools one at a time: the tool middleware of U3 holds a lock around each tool call. Each call counts and gets its own step, in the order the model wrote them.

B) Allow them and let LangGraph run them at the same time in several threads.

C) Ask the provider for one tool call per model message (the model setting `parallel_tool_calls=False`, passed by a U3 middleware; `agent/models.py` is not changed).

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A needs fewer model calls than C (a comparison of three years can search all three in one round), which helps the speed goals, and it is safe: the evidence record is not built for several threads, and two `calculate` calls at once could get the same calculation ID. B is the fastest and has that risk. C is the simplest to follow and keeps the provider's strict tool schemas guaranteed, at the price of one model call for every tool call.

[Answer]: A — Allow multiple tool calls within one model response, but execute them sequentially in their original order. This reduces unnecessary model round trips while protecting EvidenceRecord consistency, calculation ID allocation, and execution trace ordering.

## Question 7

A tool can fail in three ways. What does U3 do with each?

A) (Recommended) (1) A `ToolError`, including `NOT_COMPARABLE`, `INCOMPATIBLE_UNITS`, and wrong arguments: the code and message go back to the model as a tool message, a `TOOL_ERROR` step is shown, and the agent goes on. (2) A `LibraryFault`: the question ends with an error event with the code `LIBRARY_FAULT`. (3) Any other exception inside a tool (database, index, embedding service): the question also ends with an error event, with the code `TOOL_FAILURE`, because the model cannot repair it and would otherwise report a gap that is not a gap in the reports.

B) As A for (1) and (2). For (3) the model gets one neutral tool message ("The tool could not run") and goes on; the shown answer gets a note that part of the library could not be read. The question ends with an error only if a tool fails this way again.

C) As A for (1) and (2). For (3) every exception goes back to the model as a tool message, as `services.md` describes it.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A draws one clear line: a mistake of the model goes back to the model, a fault of the system is an error for the user and the team. B and C keep the user closer to an answer but can show "Not found in the reports" for something the reports do contain. **Effect on requirements:** FR-3.6 and US-3.1 AC5 say that a problem inside one step does not end the answer. Ending the question on a `LibraryFault` already follows from BR-U2-55 (UC-3; its approval is the subject of Question 1); option A adds other system faults. A clarification of FR-3.6 and US-3.1 AC5 would be needed ("a tool error that the model can correct"); it is listed in Section 7 as a proposal and is not applied.

[Answer]: A — Distinguish recoverable tool errors from underlying system failures. Recoverable errors should provide actionable feedback to the agent. LibraryFault must be handled before the general ToolError handler and terminate the question with LIBRARY_FAULT. Unexpected infrastructure failures should produce TOOL_FAILURE.

This distinction is especially important in financial analysis because a database or retrieval failure must never be interpreted as evidence that a company did not disclose certain information. Please record the corresponding RC-3 clarification for team review.

### Part C: System Prompt and Financial Accuracy

## Question 8

Which facts of the current question does the model get besides the fixed rules of the prompt?

A) (Recommended) A short block built by code for each question and placed in the system prompt, not in the thread: the selected company (ticker and name), the selected fiscal years with their end dates, whether this is a single-year question or a comparison, and the 13 line-item keys with their labels. The name and the end dates come from `CompanyStore`, so `QuestionService` gets one more constructor argument than `component-methods.md` shows.

B) Only the ticker and the selected years, which are already in `AgentContext`. No new dependency.

C) Nothing: the prompt is fixed, and the model learns the valid years, sections, and line items from tool errors.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A avoids wasted tool calls (`YEAR_NOT_SELECTED`, `UNKNOWN_LINE_ITEM`) out of a budget of 10, lets the model recognise a question about another company (FR-9.2), and makes fiscal years clear when they do not match calendar years (Walmart FY2026 ended on Jan 31, 2026). It costs about 300 tokens per model call and one constructor argument that U4 must pass. B costs nothing but leaves the model to guess line-item keys. C spends budget on errors. The block is not stored in the thread, so a change of selection can never leave an old block behind.

[Answer]: A — Dynamically provide the selected company, company name, fiscal years, fiscal year-end dates, comparison mode, and available financial line items in the system prompt.

This helps the agent understand the precise financial context before making decisions, reduces unnecessary tool calls, and prevents confusion between calendar years and company-specific fiscal years. The additional token cost is justified by improved accuracy.

Please document the additional CompanyStore dependency and its impact on the QuestionService interface.

## Question 9

`calculate` returns `NOT_COMPARABLE` when two selected reports state a figure on different bases (NVIDIA earnings per share after the stock split, Pfizer revenue after the reclassification), and `INCOMPATIBLE_UNITS` when the units do not fit. What does the prompt tell the agent to do then?

A) (Recommended) Do not try the same comparison again with other operands. State the values with the report each comes from, and list the change under `not_found`. One route stays open, because FR-6.5 allows it: if one passage of a selected report writes both years on one basis, the agent may calculate from the two numbers quoted from that passage; the result is labelled "based on a quoted figure".

B) As A, without the route through quoted numbers: the agent states the values and lists the change under `not_found`, nothing more.

C) No rule in the prompt; the message of the tool guides the model.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A stays inside the approved rules (FR-6.3 and D1 untouched, RC-1 not used) and still gives the user a comparable growth figure when the report prints one, with its label; `calculate` and the answer check verify the quoted numbers. Its risk: the model may quote the wrong pair, for example basic instead of diluted earnings per share; a passage carries no line item, so the check cannot catch that (BR-U2-62). B is the most careful and answers less. C leaves the outcome to chance. For `INCOMPATIBLE_UNITS` all options tell the agent to use filed figures of one unit, or `ratio` for different units, as the tool message says.

[Answer]: A — Financial comparability must take priority over producing a numerical answer.

When the tools return NOT_COMPARABLE or INCOMPATIBLE_UNITS, the agent must not manipulate or substitute operands to bypass these restrictions. It should present the individually supported figures and their sources and clearly identify the unavailable comparison.

The quoted-figure exception should remain available only when the same passage explicitly establishes that both figures represent the same financial metric, unit, scale, and accounting basis.

For example, basic EPS and diluted EPS must never be treated as interchangeable. Stock splits, accounting reclassifications, and financial restatements must be considered when comparing periods.

Keep RC-1 disabled until formally approved.

## Question 10

A question can be partly inside and partly outside the reports ("How did revenue change, and should I buy the stock?", or "Compare its margin with Microsoft's"). What does the agent do?

A) (Recommended) It answers the part that the selected reports cover, with `scope` = `answered`, and lists the other part under `not_found` with a neutral topic. `outside_reports` and `other_company` are used only when no part of the question can be answered from the selected reports. A greeting or a question about the product itself is `outside_reports` with suggestions.

B) Any part outside the reports makes the whole question `outside_reports` or `other_company`; nothing is answered.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A gives the user what the reports support and still names the gap. Its weakness: for the outside part the user sees the gap line "No supported statement on ..." and not the sentence "The annual reports cannot answer this question", which U2 writes only for a whole question (BR-U2-43); US-9.1 AC1 and AC2 are met in full only for questions that are wholly outside. B matches the wording of FR-9.1 for every such question but throws away answerable content.

[Answer]: A — Answer the supported parts of a mixed question and explicitly identify the unsupported parts under not_found. This provides useful information while maintaining the scope of the product and preventing unsupported financial conclusions.

### Part D: Answer Verification and Second Attempt

## Question 11

What starts the second attempt?

A) (Recommended) Any failure that `check()` reports, and a structured answer that is missing or invalid. This is the wording of FR-8.6 ("if the check removes anything").

B) As A, except when the only failures are `too_many_sentences`: a sixth sentence is cut without a gap line and without a second attempt.

C) Only failures of support (`unsupported_number`, `wrong_year`, `wrong_metric`, `quote_not_found`, `no_valid_citation`, `unsupported_figure`). Failures of form (`too_long`, `too_many_citations`, `too_many_sentences`, `empty_text`) are removed without a second attempt.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A needs no change to any requirement. B and C save one model call (10 to 20 seconds) in rare cases, but they read FR-8.6 more narrowly than it is written and would need a clarification of it. In every option these do not start a second attempt: a label that the code replaced, a dropped suggestion, an answer with `scope` other than `answered`, and an answer that passes the check but says little. The retry message lists each failed item with its part, the reason in plain words, a hint how to fix it, and the number of tool calls that are left.

[Answer]: A — Any answer-check failure or missing or invalid structured response should trigger one corrective attempt, consistent with FR-8.6.

The retry message should clearly identify the failed statements, validation reasons, and available evidence. The agent should preserve valid content whenever possible and focus on correcting the failed parts within the remaining tool budget.

## Question 12

The first answer failed the check and the second attempt cannot be completed: the model call fails after its retries, or the structured answer is invalid again. What does the user get?

A) (Recommended) An error event with the steps so far and no answer, as `services.md`, NFR-5.2, and D6 say. The run log keeps the first draft, its check result, and the error.

B) The checked first answer: only what passed the first check, with gap lines for what was removed and a note that the answer could not be revised. The error goes to the run log.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A is the approved behaviour and the simplest rule: one error, one message. B is more useful to the user, because the statements that passed are supported, and "no unchecked answer" still holds. But NFR-5.2 and D6 promise a clear error message after a failed model call, and `services.md` promises an error event, so B needs a clarification of both. A `LibraryFault` in the second attempt ends with an error event in both options. When the first answer was invalid and the second is invalid too, there is nothing checked to show, so both options end with the error code `ANSWER_FORMAT_ERROR`.

[Answer]: A — If the second attempt fails technically after the configured retries, return an ErrorEvent and preserve the completed execution steps. No unchecked answer should reach the user. The original draft, validation results, and failure details should remain available in the run log for debugging.

### Part E: Conversation and Memory

## Question 13

Application Design decided (Q6) that after a question the thread holds the checked answer, not the model's draft, and that tool results stay. In which form is the checked answer stored in the thread, where the model reads it for follow-up questions?

A) (Recommended) A compact text of what the user saw: the shown sentences with their citation IDs, the figure rows (label, year, value, source ID), the quotes with their IDs, the comparison rows, and the "Not found" lines. No removed text.

B) The JSON of the model's answer with the failed items deleted.

C) Only the sentences of the Answer part.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A is exactly what the user saw, keeps the IDs so that a follow-up can cite the same evidence (US-3.2 AC2), and is short. B has the form that the model must write next, but it is longer and holds fields the user never saw. C is the shortest and loses the figures and the IDs. In every option these are removed from the thread after the question: the failed first draft, the retry message, the raw JSON of the final answer, and the exchanges of blocked tool calls. The question, the tool calls that ran, and their results stay.

[Answer]: A — Store a compact representation of the final checked answer that matches what the user actually saw, including citations, financial figures, quotations, comparisons, and information gaps.

Remove rejected statements, failed drafts, internal retry messages, and raw structured output from the conversation memory. This prevents previously rejected information from influencing future answers.

## Question 14

Tool results stay in the thread for follow-up questions, and every model call sends the whole thread again (F12). A conversation with several questions that each use `read_section` can reach the context limit of the model, and the tokens of every question grow. What limits this?

A) (Recommended) The thread and the evidence record stay complete. A middleware of U3 shortens only what is sent to the model: tool results of the current question and of the question before it are sent in full; an older tool result is replaced by one line with its IDs and the hint that the tool can be called again. Questions and checked answers of all turns are always sent in full.

B) Nothing: everything is sent every time.

C) Old tool results are deleted from the thread itself after each question; the evidence record keeps them.

D) LangChain's summarisation middleware writes a summary of the older turns.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A bounds the tokens of a question without losing anything: old IDs stay valid for citations, and the answer check still reads the full text from the evidence record. Its cost is one more middleware and its tests. B is the least code; a long conversation then ends with a model error, and API usage grows with every turn (NFR-2). C is simpler than A at run time but cannot be undone within the conversation. D adds model calls and puts text that no code checked into the context. The number of earlier questions that are sent in full (one, in A) can be changed in the design.

[Answer]: A — Preserve the complete conversation and EvidenceRecord while reducing the size of older tool outputs sent to the model.

Keep the current and immediately preceding question’s tool results in full. Replace older tool results with concise evidence ID references and retrieval instructions. This balances contextual continuity, token efficiency, and evidence traceability.

## Question 15

A question ends with an error (a model failure, a `LibraryFault`, a tool failure, an answer that is invalid twice, or an unexpected exception). The thread is then left in the middle of the question (F8, F9). In what state is the conversation afterwards?

A) (Recommended) Exactly as before the question: every message of the failed question is removed from the thread, and the evidence record is put back to its state before the question (the service keeps a copy at the start of each question). The conversation and its earlier turns stay, and the next question goes on normally.

B) The thread is rolled back as in A, but evidence that the tools returned during the failed question stays in the record.

C) The conversation is closed: its thread and evidence are deleted, and the next question starts a new conversation with a new ID.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A leaves no trace of a failed question: no half-finished tool call, no draft, no evidence the model can no longer see, and no fault that stays in the record and would mark later questions (the record has no method to clear a fault). The run log is written before the roll-back and keeps everything. B is a little less code; the evidence it keeps is real, but the model cannot see it, so it only confuses the log. C is the simplest and throws away the earlier turns, which had nothing to do with the failure.

[Answer]: A — Restore both the conversation thread and EvidenceRecord to their exact state before a failed question. A failed interaction must not introduce incomplete evidence, invalid calculations, or misleading context into subsequent questions.

Preserve the earlier successful conversation history and retain failure information separately in the run log.

## Question 16

A `LibraryFault` means that the index and the stored text of a report do not agree; the library must be rebuilt with `uv run reporttrace-ingest`, and the backend must be started again. How does the service behave until then?

A) (Recommended) By question. The question ends with the error event `LIBRARY_FAULT`: the steps so far, and a message that this is a fault of the report library and not a gap in the report, with the command to rebuild it. No part of an answer is shown, even if other evidence was found. The fault and its anomalies go to the run log. The conversation is handled as in Question 15. Later questions are accepted; one fails again only if it meets the fault.

B) As A, and the service remembers the company and fiscal year of the fault: any later question whose selection includes it is refused at once, without a model call, until the backend restarts.

C) As A, and after the first fault the service refuses every question until the backend restarts.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A is simple and honest: the user can go on with other years and companies, and a question that depends on the faulty report fails each time with the same clear message, at the cost of one or two model calls. B saves those calls with a little more state. C is the strictest and blocks reports that are fine. In all options a fault is never turned into "Not found in the reports".

[Answer]: A — Handle library faults at the individual-question level. Clearly inform the user that the report library encountered a technical problem and provide appropriate recovery guidance.

A failure in one question should not permanently invalidate the entire conversation or prevent subsequent questions from being processed. Ensure that previous fault records do not incorrectly trigger errors in later questions.

## Question 17

FastAPI runs requests in several threads, so two questions for the same conversation can arrive at the same time (a double click, or two tabs with one conversation ID). They would write into one thread and one evidence record. What does the service do?

A) (Recommended) One question at a time for each conversation: while one runs, a second one for the same conversation gets the error event `CONVERSATION_BUSY` at once. Questions of different conversations run side by side.

B) The second question waits until the first has finished.

C) No protection: the product has one user, and the page does not send a second question while one runs.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A can never mix two questions and never makes a request wait without a limit (NFR-1.3 sets no overall time limit). B is friendlier when it works and can hold a request for minutes. C relies on the page and leaves a way to mix the evidence of two questions, which the answer check would then trust.

[Answer]: A — Allow only one active question per conversation. Return CONVERSATION_BUSY immediately when another request arrives for the same conversation.

Independent conversations should remain capable of running concurrently. This protects conversation memory, evidence consistency, and the accuracy of tool-call counting.

### Part F: Agent Steps

## Question 18

Which real events become steps? Every step must stand for something that really happened; the model's reasoning is never shown.

A) (Recommended) The seven kinds that exist (`SEARCH`, `READ_SECTION`, `FIGURE_LOOKUP`, `CALCULATION`, `TOOL_ERROR`, `LIMIT_REACHED`, `SECOND_ATTEMPT`) and one new kind, `ANSWER_CHECK`, for the answer check that code runs after each attempt ("Verifying citations and figures against the evidence."). This adds one value to `StepKind` in `domain.py` (U0), and U4 must be able to show it.

B) Only the seven kinds that exist. The check runs but is not a step.

C) As A, and one more kind for the model call that writes the answer ("Writing the answer from the evidence found.").

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A shows the user the one action that makes ReportTrace different, and it is a real event with a real moment in time. It changes a file of U0, so the four owners should be told. B changes nothing outside U3. C adds a step that says little. A phrase such as "Comparing financial performance across fiscal years" is used only as the description of a real `calculate` call that compares two years; no step is made up for it. The limit of 10 counts tool calls, not entries of the list: an error, the limit, the second attempt, and the check are entries too.

[Answer]: A — Introduce ANSWER_CHECK as an additional execution step.

Evidence verification is one of the most important features of our financial report analysis product. Displaying this step helps users understand that the system actively checks citations and financial figures before presenting an answer.

Please document the required StepKind change through the appropriate U0 change request and communicate its implications for U4.

## Question 19

How are the step descriptions worded?

A) (Recommended) Code builds each sentence from the real arguments of the call, in plain English, with the year and what was looked for, as US-4.1 AC1 and AC2 require. Examples:

- `Searching the FY2025 annual report for "gross margin".`
- `Opening Item 8, Note 12 of the FY2025 annual report.`
- `Retrieving the reported revenue for FY2025.`
- `Calculating the percentage change in revenue from FY2024 to FY2025.`
- `FY2023 is not one of the selected years; trying another way.` (a tool error: one fixed sentence for each error code, never the internal text)
- `The search limit of 10 steps was reached.`
- `Some statements were not supported; revising the answer.`

B) Short general sentences without arguments, for example "Retrieving reported financial figures."

C) The model writes the description: each tool gets one more argument, "purpose".

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A is always true, because it is made from what was actually called, and it meets the acceptance criteria. Its sentences are a little stiff. B reads smoothly but does not name the year or what was looked for, so US-4.1 AC1 would have to change. C sounds the most natural, but the text is no longer guaranteed to match the call, it shows the model's reasoning, and it changes the tool signatures of U2.

[Answer]: A — Generate execution descriptions deterministically from actual tool arguments.

Users should understand which financial report, fiscal year, metric, or section the agent is examining.

For example:

- Searching the FY2025 annual report for gross margin information.
- Reading Item 7 of the FY2025 annual report.
- Retrieving reported revenue for FY2024.
- Calculating the percentage change in revenue.
- Verifying citations and financial figures against the evidence.

Every description must correspond to an actual operation. Do not fabricate execution steps or expose private model reasoning.

## Question 20

When is a step sent? `ask()` yields each event the moment it exists; U4 decides whether the page shows it live (FR-4.3, Should).

A) (Recommended) One event for each tool call, sent as soon as the model has asked for the tool and before the tool runs, in the "-ing" form of FR-4.1. If the result is an error, a `TOOL_ERROR` step follows.

B) One event for each tool call, sent after the tool has finished, with what it returned ("Searched the FY2025 annual report for "gross margin": 5 passages.").

C) Two events for each call, one at the start and one at the end with the result. `Step` needs a status field (a change to `domain.py` of U0) and U4 must update a step that is already shown.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A gives the user something to read while the tool and the next model call run, and it needs no change outside U3. It does not say what a call returned. B is more informative and shows nothing while the tool works. C is the best display and costs changes in U0 and U4, the unit with the least time left. The answer itself is never streamed (Section 3, rule 9).

[Answer]: A — Emit an execution event immediately before each permitted tool call begins, followed by a TOOL_ERROR event when necessary.

This provides timely feedback and makes the application feel responsive during complex financial analysis. The final answer should remain unavailable until evidence verification is complete.

### Part G: Question Service and Run Log

## Question 21

How is the run log laid out?

A) (Recommended) One JSON line for each question, written when the question ends, also when it ends with an error. One file for each day in UTC: `data/logs/runs-YYYY-MM-DD.jsonl`.

B) One JSON line for each question, all in one file `data/logs/runs.jsonl`.

C) One line for each event as it happens (step, tool call, draft, check) and a summary line at the end.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A follows `components.md` C9 ("one record for each question"), is easy for the evaluation to read, and keeps files small. A crash of the process in the middle of a question loses that one record. B is the same with one growing file. C would survive a crash and matches one sentence of `tech-env.md` ("each update becomes ... a line in the run log"), but a reader must then put the lines of one question together again.

[Answer]: A — Store one JSONL record for each completed or failed question, organized into separate files by UTC date.

This structure simplifies debugging, performance monitoring, evaluation, and analysis of agent behavior. Each record should contain sufficient information to reconstruct the execution sequence and understand why a particular answer was produced.

## Question 22

`RunRecord` in `domain.py` lacks things that FR-10.1, FR-8.8, and UC-3 need: an ID of the run, an error code, the anomalies and faults of the evidence record, the count of removed statements without the logged-only items, errors of the structured output, the name of the model, and the end time. `ToolCallRecord` lacks the attempt, the duration, the error code, and whether a call was blocked. Where do these fields go?

A) (Recommended) Into `RunRecord` and `ToolCallRecord` in `domain.py`, each with a default value, through a recorded change request to U0. The U0 design already says "U3 may add fields to `RunRecord` in its Functional Design".

B) `domain.py` stays as it is. U3 defines its own record in `agent/run_log.py` that holds a `RunRecord` and the new fields.

C) No new fields: anomalies and faults are written into the text of `error`.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A keeps one record type that U4 and the evaluation can read, and defaults keep existing code and tests working. It touches a file that all four members own, so they should be told. B touches nothing outside U3 and gives the log two types to understand. C loses structure: the team could not count faults or removed statements from the log (FR-8.8). The full field list is written in `domain-entities.md` for review.

[Answer]: A — Extend RunRecord and ToolCallRecord with backward-compatible default fields through a documented U0 change request.

Include run ID, model name, attempt number, execution duration, error codes, anomalies, library faults, blocked calls, removed-statement counts, and other required evaluation information.

These records should support systematic analysis of answer accuracy, tool efficiency, evidence failures, and retry behavior.

Ensure that API keys, authorization headers, endpoint credentials, and SEC contact information are never written into logs.

### Part H: Testing and Integration

## Question 23

All automated tests of U3 run offline with the scripted fake model (NFR-2.4, NFR-6.9). They cannot show how GPT-4o behaves with the prompt, the four real tools, and the strict schema together, which has not been checked through the Cornell API (Section 2.3). How is this checked before U4 builds on U3?

A) (Recommended) A small module of U3 that is run by hand, outside `pytest`: it asks three fixed questions (one figure question for one year, one comparison of two years, one question outside the reports) against the local demo library with the real model, prints the events, and writes the run log. One run makes at most about 30 model calls. It needs the demo library on the laptop that runs it.

B) A fourth check in `api_check` of U0: the four real tool schemas and the strict `AgentAnswer` schema with one model call on a tiny temporary library. No demo library is needed; it changes a module of U0.

C) No live check in U3. The first real run is the evaluation of U4.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A finds problems of the prompt and of the provider while U3 can still be changed, at a small and known cost in API usage, and its result is recorded in the code summary. This laptop has no demo library yet, so either it is built here or a teammate with the library runs the module. B checks that the provider accepts the request but says little about the prompt. C costs nothing now and moves the risk to the last day.

[Answer]: A — Introduce a dedicated manual U3 smoke test using the real Cornell API, all four production tools, the strict AgentAnswer schema, and the demo library.

The existing schema checks do not fully establish that the complete agent, middleware, tool execution, evidence validation, and conversation service work together under real conditions.

The three smoke-test scenarios should include:

1. A single-year financial question requiring retrieval and numerical evidence.
2. A multi-year financial comparison requiring retrieval, calculation, and verification.
3. An unsupported or out-of-scope question requiring an appropriate refusal or honest gap.

Keep this smoke test separate from pytest. All automated tests must remain offline. Do not execute paid API calls until I explicitly authorize the live test.

### Part I: Records

## Question 24

Section 2.4 lists differences between the approved application design and the code as it is after UC-3, and some answers above add more (Section 6). How are they recorded?

A) (Recommended) `domain-entities.md` of U3 holds a table "Differences from the approved application design". In addition, one dated note is appended to `component-methods.md` and to `services.md` that points to that table; their approved wording is kept. The notes are recorded in `audit.md` as a change request.

B) The table in the U3 documents only. `component-methods.md` and `services.md` are not touched.

X) Other (please describe after the answer tag below)

**Recommendation and trade-offs.** A lets Jiayi Luo, who builds U4 from `component-methods.md`, find the real signatures in the documents that U4 is built from. It edits two approved Inception documents, by appending only. B edits nothing that is approved and leaves the approved documents saying something the code does not do; UC-3 left them in that state.

[Answer]: A — Maintain a clear record of differences between the approved application design and the actual implementation.

Include a dedicated interface difference table in U3 domain-entities.md and append dated references to component-methods.md and services.md through the appropriate change process.

Preserve the original approved content and document the reason for every interface change. This is particularly important for AnswerChecker(selection), build_checked_answer, CompanyStore, LibraryFault, and the structured output strategy.

---

## 5. Planned Tests and Coverage of the 23 Acceptance Criteria

All tests are offline: the scripted fake model, fake embeddings, the sample library or a custom library in `tmp_path`, the real tools, and the real answer check. The fake model answers on the strategy chosen in Question 3, so tests and production share one path; a recording fake (a new helper of U3 in `tests/fakes/`, `fake_model.py` of U0 unchanged) also shows which tools and which schema were bound before each model call. Coverage of the U3 modules is to be at least 80% (NFR-6.7). Three small `hypothesis` properties are planned although NFR-6.8 does not require them for U3: for any scripted sequence of calls over two attempts at most 10 tools run; the registry never returns a conversation with another selection; a step description holds no ID that was not an argument of its call.

### 5.1 Acceptance Criteria

| AC | What the test shows | Test level |
| --- | --- | --- |
| US-2.2 AC4 | After a change of selection the same conversation ID gives a new ID, an empty evidence record, and a model input without the earlier turns | Unit (registry), integration |
| US-2.2 AC5 | Changing back to the first selection gives a new conversation again; the old one is gone | Unit (registry) |
| US-3.1 AC3 | A scripted run searches, searches again with other words, looks up a figure, and calculates; all calls run and none beyond 10 | Integration |
| US-3.1 AC4 | An eleventh call is blocked; an answer event still arrives with `limit_reached`, the note of U2, and a `LIMIT_REACHED` step | Unit (middleware), integration |
| US-3.1 AC5 | A tool error becomes a tool message and a `TOOL_ERROR` step; the answer still arrives; `ask()` never raises | Unit (middleware), integration |
| US-3.1 AC6 | A model failure gives one error event with the steps so far and no answer event; the run log holds the error | Integration |
| US-3.2 AC1 | The model input of a follow-up holds the earlier question and the checked answer | Integration |
| US-3.2 AC2 | A follow-up cites a figure found for the earlier question, calls no tool, and passes the check | Integration |
| US-3.2 AC4 | A new service with a new registry does not know an old ID and starts a new conversation | Unit |
| US-3.2 AC5 | As US-2.2 AC4, seen from the follow-up | Integration |
| US-4.1 AC1 | The description of a search names the year and the query | Unit (steps) |
| US-4.1 AC2 | Opening a section, a figure look-up, and a calculation are described in the same way | Unit (steps) |
| US-4.1 AC4 | Steps of the second attempt follow a `SECOND_ATTEMPT` step in the same list, with rising index | Integration |
| US-5.1 AC1 | In a comparison the steps show one search for each selected year, each with its year | Integration |
| US-8.1 AC5 | A first answer with an unsupported number starts one second attempt; both attempts together run at most 10 tools | Integration |
| US-8.1 AC6 | When the first attempt used all 10 calls, the second attempt is given no tools and runs none | Unit (middleware), integration |
| US-8.1 AC7 | What fails the second check is removed, the rest is shown, and there is no third attempt | Integration |
| US-8.2 AC1 | `not_found` topics of the agent arrive as gap lines in the answer event | Integration |
| US-8.2 AC3 | The removed text is in no event and is in the run record with its reason and attempt | Integration |
| US-9.1 AC1 | An answer with `outside_reports` gives the note of U2 and no sentence, figure, or quote | Integration |
| US-9.1 AC2 | The same for a question about a stock price or news | Integration |
| US-9.1 AC3 | The suggestions arrive, at most three, none with a number | Integration |
| US-9.1 AC4 | An answer with `other_company` gives the note that names the selected company | Integration |

### 5.2 The Scenarios Named in the Request

| Scenario | Planned test |
| --- | --- |
| A question about one year | The figure question on the sample library, with a quote and a calculation |
| A comparison of several years | Two selected years, one search for each, comparison rows, a row that becomes `incomplete` |
| Follow-up questions and reuse of evidence | US-3.2 AC1 and AC2; the thread after the first question holds no draft and no retry message |
| A change of company or years | US-2.2 AC4 and AC5; evidence of the old selection is refused by the check |
| Several tool calls in sequence, and several in one message | US-3.1 AC3; two calls in one model message run one after the other and count as two |
| The limit of 10 calls | US-3.1 AC4, US-8.1 AC6; a batch that crosses the limit runs only its first calls |
| The correction in the second attempt | Wrong citation, wrong number, unsupported sentence: each fixed in the second attempt; the retry message names each failure |
| Figures that cannot be compared | A custom library with a split and a restatement: `NOT_COMPARABLE` goes back to the model, the answer states both values and lists the change as not found, the note of U2 is shown, and `USE_MOST_RECENT_REPORT` stays off |
| Missing information and questions that cannot be answered | No passage found; a missing line item; `outside_reports`; `other_company` |
| Failures of the model service and of the library | Model failure in the first and in the second attempt; `LibraryFault` from an empty index; a database error inside a tool; the state of the conversation afterwards (Question 15) |
| A structured answer that fails | Invalid once and then valid; invalid twice (`ANSWER_FORMAT_ERROR`); the same strategy as production |
| U3 with the real tools and the real check | Every integration test above |
| The run log | One line per question; no key, base URL, or contact string in any line, also when an exception text holds the test key; anomalies and faults recorded |

---

## 6. Possible Effects on Requirements, User Stories, and Other Units

No approved document was changed by this plan. The table says what each option would touch.

| Question and option | What it would touch | Kind of effect |
| --- | --- | --- |
| Question 1 A, B | Who approves a change to U2 (`unit-of-work.md` names Chengcheng Chen as its owner) | A recorded statement of Xihe Xu about a team agreement; the document is not edited |
| Question 1 B, C | `unit-of-work.md` Section 4 (order of the units) | A recorded exception; the document is not edited |
| Question 7 A, B, C | FR-3.6, US-3.1 AC5; the failure table of `services.md` | A clarification is needed for `LibraryFault` in every option (it follows from UC-3), and for other system faults in option A. Proposed in Section 7; not applied |
| Question 8 A | `component-methods.md` C10 (constructor of `QuestionService`); U4 passes the `CompanyStore` | Interface |
| Question 10 A | US-9.1 AC1 and AC2 are met in full only for questions wholly outside the reports | Interpretation |
| Question 11 B, C | FR-8.6 | A clarification would be needed |
| Question 12 B | NFR-5.2, D6, `services.md` | A clarification would be needed |
| Question 18 A, C | `StepKind` in `domain.py` (U0); the display of steps in U4; the word "step" in `stories.md` Section 1 means a tool call, while the list also holds other entries | Change to U0; a note for U4 |
| Question 20 C | `Step` in `domain.py` (U0); the display in U4 | Change to U0 and U4 |
| Question 22 A | `RunRecord` and `ToolCallRecord` in `domain.py` (U0) | Change to U0, with defaults |
| Question 23 B | `api_check` (U0) | Change to U0 |
| Question 24 A | `component-methods.md`, `services.md` | Notes appended; the approved wording is kept |
| Section 2.4 | `component-methods.md` C6, C8, C10; `services.md` | Already different since UC-3, whatever is answered |

With the recommended options, no functional requirement and no user story is rewritten. Three points then need a word from the team: the clarification of FR-3.6 and US-3.1 AC5, the new value of `StepKind`, and the new fields of `RunRecord`.

---

## 7. Open Points That This Plan Does Not Decide

Nothing below was decided or approved in this file.

| No. | Open point | Who decides |
| --- | --- | --- |
| 1 | Approval of the U2 rules and code changed by UC-3; points 1 to 3 of Section 5 of `u2-evidence-functional-design-plan.md` | The member named by the answer to Question 1 (recorded so far: Chengcheng Chen) |
| 2 | The open merge of `origin/main` (Question 2) and the push that lets the team see UC-3 | Xihe Xu |
| 3 | RC-1 (FR-6.3 and D1: the value of the most recent selected report). Proposed, not approved, not applied. U3 is designed on the approved rule | The team |
| 4 | UC-2 (U1 stores the us-gaap concept of a figure). Until then "total revenue(s)" is refused for a revenue figure filed under another label | Zheng Kang, the team |
| 5 | RC-2 (NFR-2.2 and the cut of `read_section` after 20 passages) | The team |
| 6 | Proposal RC-3, written here for the first time and not applied: FR-3.6 and US-3.1 AC5 say that a problem inside a step does not end the answer. Since UC-3 a fault of the library ends the question with a clear error. The two sentences could say "a tool error that the model can correct" | The team |
| 7 | The fields with defaults that U2 added to `domain.py`, and the changes to `domain.py` that Questions 18 and 22 may add | The four owners of U0 |
| 8 | The review of U0 after UC-1 by Chengcheng Chen and Jiayi Luo | Chengcheng Chen, Jiayi Luo |
| 9 | The demo library is not on this laptop. The live check of Question 23 A needs it | Xihe Xu, or a teammate who has the library |

---

## 8. Analysis of the Answers (2026-12-15T20:24:11Z)

The answers of Xihe Xu of 2026-12-15T20:09:19Z were read against each other, against the requirements and user stories, and against the code of U0, U1, and U2. **No contradiction was found, and no answer needs a follow-up question.** The points below record how each answer that adds conditions or leaves room for reading is applied in the design. Each point is written into the rules of the design documents.

| No. | Answer | Reading applied in the design |
| --- | --- | --- |
| 1 | Question 1 C | U3 Functional Design is generated now, with the working tree after UC-3 as its baseline. Chengcheng Chen keeps the approval of U2. The exception to `unit-of-work.md` Section 4 is "subject to team agreement": it is listed as an open team decision, and nothing records it as agreed. U3 Code Generation does not start before the owner's approval of U2 is recorded. If the owner's review changes U2, the affected U3 rules are revised through the workflow |
| 2 | Question 2 A | The files of the merge and of UC-3 are staged; the list of staged files is shown to Xihe Xu; no commit is made before Xihe Xu confirms, and nothing is pushed. The U3 plan and design documents are not part of the merge commit unless Xihe Xu asks for it. `audit.md` and `aidlc-state.md` are single shared files, so they also carry the U3 entries |
| 3 | Question 6 A | Verified offline on 2026-12-15 (fake model, no network): without protection, the calls of one model message ran at the same time in three threads; with `max_concurrency=1` in the run config, or with a lock, they ran one after another in the model's order. The design uses both, and a test checks the order |
| 4 | Question 7 A | `LibraryFault` is checked before `ToolError` because it is a subclass of it. Ending a question on a system failure other than a library fault (`TOOL_FAILURE`) goes beyond the wording of FR-3.6 and US-3.1 AC5. The clarification RC-3 is recorded for team review and is not applied to `requirements.md` or `stories.md` |
| 5 | Question 9 A | The answer narrows the quoted-figure route: the agent may calculate from two numbers of one passage only when that passage itself makes clear that both are the same metric, unit, scale, and accounting basis. The answer check verifies that the numbers stand in the passage, but it cannot verify the basis (Section 12.7 of the U2 business rules). This rule therefore rests on the system prompt and is measured by the live check and by the evaluation of U4 |
| 6 | Question 11 A | "Available evidence" is given to the model as a list of the evidence IDs of the conversation, grouped by kind and capped at 40, because the texts are already in the thread. The retry message asks the model to keep the items that passed unchanged |
| 7 | Question 19 A | The verbs of the examples are used ("Searching ... for information on", "Reading", "Retrieving reported", "Calculating", "Verifying"). US-4.1 AC1 and AC2 require each description to name the fiscal year and what was looked for. The search query is therefore shown in quotation marks, and a calculation names its years whenever the evidence gives them ("from FY2024 to FY2025"). No description holds an evidence ID |
| 8 | Question 20 A | "Permitted" is read as "executed": a step is sent just before an executed call runs. A blocked call gets no step of its own; the first blocked call of a question gives one `LIMIT_REACHED` step. The step is written as a custom stream event by the tool middleware, which was verified offline on 2026-12-15. The service streams with `stream_mode=["updates", "custom"]`; FR-4.3 names `"updates"`, which is still used, so this is not a change to FR-4.3 |
| 9 | Questions 15 and 16 | An earlier fault cannot end a later question, for two reasons. The service ends a question only on a `LibraryFault` raised during that question, never because `EvidenceRecord.faults()` is not empty. A failed question is also rolled back, which removes the faults it added |
| 10 | Question 22 A | "Blocked calls" are logged as tool-call records with the status `blocked`. "Removed-statement counts" are defined in the business rules: the removed items of the shown answer whose reason is a check failure, plus the number of failures of each attempt |
| 11 | Question 23 A | The live check is designed, not run. It makes no call to the API until Xihe Xu authorizes it explicitly. The demo library is not on this laptop |
| 12 | Question 24 A | The notes for `component-methods.md` and `services.md` are written in the U3 `domain-entities.md` (change request UC-5) and appended when this design is approved. Until then, no approved document is edited |

**Dependencies between answers.** Questions 4 and 5 (what is counted, and the limit check that sees blocked calls); Questions 13 and 14 (the message IDs that mark questions, retries, and checked answers); Questions 15 and 16 (roll-back and fault handling); Questions 18 and 22 (one change request to U0, UC-4); Questions 8 and 24 (the new constructor of `QuestionService`).

**Effects on requirements and user stories.** No functional requirement, non-functional requirement, decision, or user story is rewritten by these answers. The following effects are reported to Xihe Xu:

- **RC-3 (Question 7).** A proposed clarification of FR-3.6 and US-3.1 AC5. It needs team approval.
- **US-9.1 AC1 and AC2 (Question 10).** For a question that is partly outside the reports, the user sees a gap line for the outside part, not the sentence "The annual reports cannot answer this question". This is a reading of the criteria, not a change.
- **The glossary entry "Step" in `stories.md`.** The step list also holds check, limit, error, and second-attempt entries; the limit of 10 counts tool calls. This already held for the approved step kinds and needs no change.
- **FR-4.3 (Question 20).** The custom stream mode is added to the `"updates"` mode that FR-4.3 names. This is not a change.

**Changes outside U3 that these answers need** (Section 15 of the U3 `business-rules.md`):

- UC-4: `StepKind.ANSWER_CHECK` and new fields with defaults in `RunRecord` and `ToolCallRecord` in U0's `domain.py`. It needs the four owners of U0.
- UC-5: notes appended to `component-methods.md` and `services.md`, including the new constructor of `QuestionService` that U4 calls.

---

## 9. Final Detail Review (R1, 2026-12-15)

At the approval prompt, Xihe Xu asked for changes (audit entry of 2026-12-15T20:35:09Z): a final detail review of six points, with the design documents changed wherever a problem is confirmed. This is the "Request Changes" option of the stage. **The design is not approved.**

**The two preconditions of Section 0 after this request.** The merge is done: local merge commit `1628379` of 2026-12-15 (parents `4f8e084` and `085249a`), with the UC-3 changes, this plan, and the three design documents. Nothing is pushed. The approval of U2 after UC-3 by Chengcheng Chen is still not on record.

### 9.1 Steps

- [x] Record the request in `audit.md` as changes requested, not as an approval
- [x] Check the staged merge against the five points named by Xihe Xu and make the local merge commit (no push)
- [x] Read the three design documents again against the U2 code after UC-3, `requirements.md`, `stories.md`, the review findings F2.1 to F2.7, and the installed LangChain and LangGraph sources
- [x] Check offline, with the scripted fake model, the facts that the changes depend on (Section 9.2)
- [x] Point 1, agent behaviour: change the system prompt; add BR-U3-69, BR-U3-72, and BR-U3-73
- [x] Point 2, financial accuracy: add BR-U3-74 to BR-U3-77, the table "Who Guards What", and the three cases of the earlier review
- [x] Point 3, tool budget: add BR-U3-70 and BR-U3-71; extend the table of cases to 13
- [x] Point 4, conversations and recovery: add BR-U3-78 to BR-U3-80; change the roll-back method; add the table "What the Next Question Can See"
- [x] Point 5, run log and events: add BR-U3-81 to BR-U3-85; rewrite the flow of `ask` around one `finish`
- [x] Point 6, consistency: the order of the middleware, US-9.1 AC4, the compact answer, the events and types of `domain-entities.md`, the traceability of the 23 acceptance criteria, and the test plan
- [x] Validate the three documents: rule numbers, references to rules and tests, the 23 acceptance criteria, tables, code fences, and character set
- [x] Update `aidlc-state.md` and record every change in `audit.md`
- [x] Present the review result, the open approvals, and the completion message with its two options
- [x] Xihe Xu approves the design or asks for further changes (the open step of Section 1 is done together with an approval)

### 9.2 Facts Checked Offline for the Review

Every check used the scripted fake model and the sample library in a temporary folder. No network was used, no paid call was made, and no project file was changed by a check.

| No. | Fact | Use in the design |
| --- | --- | --- |
| R1 | LangChain 1.6.0 composes the hooks that wrap a model call so that the first middleware in the list is the outermost (`_chain_model_call_handlers`) | BR-U3-12: the guard becomes the innermost hook |
| R2 | In LangGraph 1.3.3, a call to a tool name that does not exist reaches `wrap_tool_call` with no tool object and gets the tool message "Error: ... is not a valid tool" | BR-U3-71 |
| R3 | A `wrap_tool_call` wrapper can return an error tool message itself without running the tool; the evidence record is unchanged, and the run goes on | BR-U3-69 |
| R4 | When the caller stops reading while the first call of a batch runs, closing the stream waits for that call, and the second call of the batch still runs | The stop flag of BR-U3-13 and BR-U3-83 |
| R5 | With a stop flag that the wrapper reads, the second call does not run | The same |
| R6 | After a cancel or a failure during a batch, the result of the finished call is a pending write without a fixed message ID. Removing the question's messages by ID then fails with "Attempting to delete a message with an ID that doesn't exist" | The roll-back of the first version was wrong for this case |
| R7 | An empty update of the thread, followed by the removal by ID, restores the thread exactly in four cases (a cancel or a failure; a first or a later question), and the next question is answered normally. Copying the earlier checkpoint with `as_node="__copy__"` works as well | The roll-back method of Section 7 of `business-logic-model.md` |
| R8 | The fixed suggestion "To ask about another company, change the selection." passes the real U2 check and reaches the shown answer, with the note of BR-U2-43 | BR-U3-29, US-9.1 AC4 |

### 9.3 What the Review Changed

Section 16.7 of `business-rules.md` lists the finding and the change for each of the six points. In numbers: 17 rules added (BR-U3-69 to BR-U3-85), 22 rules revised and marked, three parts of the system prompt rewritten, 20 tests added and 5 changed (88 in all), and 11 of the 23 rows of the traceability table extended. Sections 3 to 7, 10, 11, and 12 of `business-logic-model.md` and Sections 2 to 4 and 6 of `domain-entities.md` were changed.

### 9.4 Behaviour That the Review Added and That No Answer of Section 4 Decided

These follow from the six review points, and Xihe Xu decides on them with the approval of the design.

| No. | Behaviour | Rule | Alternative |
| --- | --- | --- | --- |
| 1 | A call repeated within one question is not run again; it still counts towards the limit and shows a `TOOL_ERROR` step | BR-U3-69 | Leave it to the prompt alone; the repeat then runs and costs a tool run |
| 2 | The question of a conversation that is cleared or left stops with the new code `CONVERSATION_CLOSED`, and no answer of a closed conversation is sent | BR-U3-78 | Let the question run to its end; the page then has to drop the late answer |
| 3 | A conversation whose roll-back fails is deleted, and the next question starts a new conversation | BR-U3-79 | Keep a conversation that may be half rolled back |
| 4 | The gate keeps one counter for the question and refuses to run a call beyond 10, as a second guard behind `ToolCallLimitMiddleware` | BR-U3-70 | Rely on the middleware alone, as before |
| 5 | For another company, the first suggestion is the fixed sentence about changing the selection | BR-U3-29 | Ask the U2 owner for a fixed sentence in the note of BR-U2-43 |

Effects on other units: UC-4 has two more fields with defaults (`question_length`, `conversation_reset`) and the status value `cancelled`. U4 must show `CONVERSATION_CLOSED` as a message and must close the iterator of `ask` when the page disconnects.

### 9.5 Open Approvals After the Review

Nothing below was approved in this file or in this session.

| No. | Item | Who decides | State on 2026-12-15 | Effect on U3 Code Generation |
| --- | --- | --- | --- | --- |
| 1 | U3 Functional Design, as changed by review R1 | Xihe Xu | Not approved; waiting at the approval prompt | Blocks it: the stage gate |
| 2 | U2 rules and code after UC-3 | Chengcheng Chen | No approval on record. UC-3 is in the local merge commit only; it cannot be reviewed by others before a push or another way of sharing | Blocks it (Question 1 C) |
| 3 | The exception of Question 1 C: U3 Functional Design before the approval of U2 | The team | Proposed by Xihe Xu; no agreement on record | Does not block it technically; to be agreed, because the design was made under it |
| 4 | UC-4: `StepKind.ANSWER_CHECK` and the new fields of `RunRecord` and `ToolCallRecord` in U0 `domain.py` | The four owners of U0 | Proposed; not approved; not applied | Blocks the steps that change `domain.py`, on which the steps, the run log, and the service depend |
| 5 | RC-3: wording of FR-3.6 and US-3.1 AC5 for faults of the system | The team | Proposed; not approved; not applied | To be decided before the plan is approved: it decides one branch of `ToolGateMiddleware` (`TOOL_FAILURE`, BR-U3-16) and the tests UT-M3 and IT-20 |
| 6 | UC-5: notes appended to `component-methods.md` and `services.md` | Xihe Xu, with the approval of this design; the team is informed | Proposed; the notes are written in `domain-entities.md` Section 7 and not appended | Does not block it; done when item 1 is approved |
| 7 | RC-1, UC-2, RC-2 | The team; Zheng Kang for UC-2 | Proposed; not approved; not applied | Do not block it; U3 is designed on the approved rules |
| 8 | Review of U0 after UC-1 | Chengcheng Chen, Jiayi Luo | Open | Does not block it |
| 9 | The live check with the real model (Question 23) | Xihe Xu | Not authorized; the demo library is not on this laptop | Does not block it; run after the code, when authorized |

---

## 10. Approval and Supplementary Requirements (2026-12-15)

Xihe Xu, the owner of U3, approved the U3 Functional Design as revised by review R1 on 2026-12-15T21:39:00Z ("Continue to Next Stage"). The message is recorded complete in `audit.md` under that time. It also gives supplementary requirements, which are part of the approval and are written into the design documents. **The approval covers the U3 Functional Design only.** It does not approve the Code Generation plan, and it is not an approval in the name of any other member. Sections 9.1 to 9.5 are kept as they were written before the approval; Section 10.5 gives the state after it.

### 10.1 Steps

- [x] Record the approval message, complete and unchanged, in `audit.md`
- [x] Write the supplementary requirements into `business-rules.md`, `business-logic-model.md`, and `domain-entities.md` (Section 10.2)
- [x] Validate the three documents again: 88 rules, 89 planned tests, the 23 acceptance criteria, references, tables, and character set
- [x] Apply change request UC-5 (Question 24 A): append the dated notes to `component-methods.md` and `services.md`; their approved text is not changed
- [x] Mark the open steps of Sections 1 and 9.1 as done
- [x] Update `aidlc-state.md`
- [x] Check again every approval that U3 Code Generation depends on, from the records only (Section 10.5)

### 10.2 How Each Point of the Approval Is Applied

| No. | Point of the approval | Where it stands in the design |
| --- | --- | --- |
| 1 | BR-U3-69 agreed: a repeated call is refused and counts towards the 10 calls. Tell an invalid repeat apart from a new try that has a reason. When a call failed for lack of evidence and the agent has since retrieved that evidence, the new try is allowed | BR-U3-69 rewritten; BR-U3-87 added. The gate keeps, for each calculation that returned an error, the sources that were missing; the same call runs again when one of them is in the evidence now. Tests UT-M9 and IT-33 changed |
| 2 | The run log tells apart the calls that ran, the repeats that were refused, the calls blocked over the limit, and the budget used | BR-U3-88 added; BR-U3-70 changed. Fields `executed_tool_calls`, `repeated_tool_calls`, `blocked_tool_calls`, and `budget_used` (executed plus repeated, never more than 10); status `repeated` for one call. Tests UT-Q7 and UT-P6 changed |
| 3 | BR-U3-78 agreed: a question whose conversation is cleared or left is stopped with `CONVERSATION_CLOSED` | No change; the rule stands as written |
| 4 | BR-U3-79 agreed: a conversation whose roll-back fails is deleted, and `conversation_reset=true` is logged | No change; the rule stands as written |
| 5 | FR-3.3 stays for a comparison of three years and several line items. The core of the question first, evidence reused, the calls divided between searches, figure look-ups, and calculations. What cannot be finished is named exactly. No own arithmetic, no invented number, no way round the limit | BR-U3-86 added; the system prompt changed in "How to work" 3, 6, and 8. Test IT-34 added |

### 10.3 A Reading by the AI That Xihe Xu May Want to Check

"A new try that has a reason" is applied to `calculate` only. Its result depends on the evidence record: the same call fails with `UNSUPPORTED_OPERAND` while a source is missing and succeeds once the source is retrieved (checked in `src/reporttrace/evidence/calculate.py`). The three library tools (`search_report`, `read_section`, `find_financial_data`) read a library that does not change during a question, so the same call with the same arguments gives the same result and is always refused as an invalid repeat. A call with a changed query, section, year, or line item is not a repeat at all and always runs. If a wider rule is wanted, it is a change to BR-U3-69 and BR-U3-87 through "Request Changes".

### 10.4 Whether a Formal Change Approval Is Needed

| Item | Result |
| --- | --- |
| Requirements and user stories | None is changed. FR-3.3 stays as approved. RC-3 (FR-3.6, US-3.1 AC5) was already proposed and is still open |
| UC-4 (U0 `domain.py`) | The proposal grows by the fields `repeated_tool_calls` and `budget_used` and by the status value `repeated`. It was open before and still needs the four owners of U0. Nothing of it is applied |
| UC-5 (`component-methods.md`, `services.md`) | Applied on 2026-12-15 with this approval, as Question 24 A says: one dated note appended to each file. The other members are informed; the owner of U4 builds from these files |
| U2 | Nothing in U2 is changed by the supplementary requirements |
| U4 | U4 must show `CONVERSATION_CLOSED` as a message and must close the iterator of `ask` when the page disconnects. This is an obligation for the U4 design, not a change to an approved document |

### 10.5 Approvals After This Approval (checked from the records on 2026-12-15)

Nothing below was approved in this file or in this session, except item 1, which Xihe Xu approved in their own words.

| No. | Item | Who decides | State | Effect on U3 Code Generation |
| --- | --- | --- | --- | --- |
| 1 | U3 Functional Design (review R1 and the supplementary requirements) | Xihe Xu | **Approved 2026-12-15T21:39:00Z** | Met |
| 2 | U2 rules and code after UC-3 | Chengcheng Chen | No approval on record. UC-3 is in local commits only; the other members cannot read it before it is pushed or shared in another way | Blocks the generation of code (Question 1 C). The plan can be written |
| 3 | The exception of Question 1 C | The team | Proposed by Xihe Xu; no agreement on record | To be agreed; the design and the plan were made under it |
| 4 | UC-4 | The four owners of U0: Zheng Kang, Chengcheng Chen, Xihe Xu, Jiayi Luo | Proposed; not approved; not applied. No statement of any of the four is on record | Blocks the step that changes `domain.py` and every step that needs the new fields |
| 5 | RC-3 | The team | Proposed; not approved; not applied | Decides one branch of `ToolGateMiddleware` (`TOOL_FAILURE`) and the tests UT-M3 and IT-20 |
| 6 | UC-5 | Xihe Xu, with the approval of this design | **Applied 2026-12-15** | Met |
| 7 | RC-1, UC-2, RC-2 | The team; Zheng Kang for UC-2 | Proposed; not approved; not applied | Do not block it |
| 8 | Review of U0 after UC-1 | Chengcheng Chen, Jiayi Luo | Open | Does not block it |
| 9 | The live check with the real model (Question 23) | Xihe Xu | Not authorized | Does not block it; run after the code, when authorized |
| 10 | The U3 Code Generation plan | Xihe Xu | Not written at the time of this record | The stage gate of Code Generation |
