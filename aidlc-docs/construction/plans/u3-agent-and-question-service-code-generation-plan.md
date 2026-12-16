# Code Generation Plan: U3 Agent and Question Service

**Status: approved by Xihe Xu on 2026-12-15T22:09:40Z, with the instruction to execute it directly (Section 0.7). Part 2 (Generation) follows the steps of Section 5.** The plan was prepared ahead of its preconditions on 2026-12-15; Sections 0.1 to 0.6 are kept as they were written then.

**Code Generation approved by Xihe Xu on 2026-12-16T02:05:05Z, as changed by UC-6 and UC-7 (Section 13).** The approvals of other members named in Section 0 are still open.

This file is Part 1 (Planning) of the Code Generation of U3 (owner: Xihe Xu). Once it is approved and its gates are open (Section 0), it is the single source of truth for Part 2: the code is generated step by step exactly as written here, and each step is marked when it is done. It follows the design that Xihe Xu approved on 2026-12-15T21:39:00Z, in `aidlc-docs/construction/u3-agent-and-question-service/functional-design/`:

- `business-rules.md`: the rules BR-U3-1 to BR-U3-88, the system prompt, the retry messages, and the error messages;
- `business-logic-model.md`: the flows, the 89 planned tests, and the traceability of the 23 acceptance criteria;
- `domain-entities.md`: the types, the change UC-4, and the interface for U4.

Nothing in this file is an approval, and nothing is recorded in the name of a member who did not say it.

---

## 0. Status, Preconditions, and Open Approvals

### 0.1 Why This Plan Exists Before Every Precondition Is Met

The request of Xihe Xu of 2026-12-15T21:39:00Z asks to check the approvals again, to do the work that the workflow allows while approvals are open, and to show the complete plan for approval. Writing a plan changes no code and no approved document, so it is allowed; generating code is not. The Functional Design plan of U3 was prepared in the same way (its Section 0). **The Code Generation stage of U3 is not formally started by this file, and Part 2 does not start before the gates of Section 0.2 are open.**

### 0.2 Preconditions and Gates (checked from the records on 2026-12-15)

Sources: `audit.md`, `aidlc-state.md`, the Git history, and `git ls-remote origin` (`origin/main` is still `085249a`, so no member has pushed a new record).

| No. | Precondition | State | Gate |
| --- | --- | --- | --- |
| 1 | The U3 Functional Design is approved | **Met.** Approved by Xihe Xu on 2026-12-15T21:39:00Z, with supplementary requirements that are written into the design | None |
| 2 | UC-5: the notes in `component-methods.md` and `services.md` | **Met.** Applied on 2026-12-15 with that approval | None |
| 3 | The merge of `origin/main`, UC-3, and the U3 design are committed | **Met locally.** Commits `1628379` and `beec25f` on `main`; nothing is pushed. The other members cannot read UC-3, UC-4, RC-3, or the U3 design before these commits are shared | None for writing code. Sharing is needed for items 5 to 8 |
| 4 | This plan is approved by Xihe Xu | **Open** | **G1**: before Step 1 |
| 5 | The U2 rules and code after UC-3 are approved by the U2 owner, Chengcheng Chen (Question 1 C of the Functional Design plan) | **Open.** No approval is on record | **G2**: before Step 1 |
| 6 | RC-3 (wording of FR-3.6 and US-3.1 AC5 for faults of the system) is decided by the team | **Open.** Proposed; not approved; not applied | **G4**: before Step 4 |
| 7 | UC-4 (`StepKind.ANSWER_CHECK` and new fields with defaults in `RunRecord` and `ToolCallRecord`, in U0 `domain.py`) is approved by the four owners of U0 | **Open.** No statement of any of the four owners is on record | **G3**: before Step 9 |
| 8 | The exception of Question 1 C (U3 design and plan before the approval of U2) is agreed by the team | **Open.** Proposed by Xihe Xu | Not a gate. It is to be agreed, because the design and this plan were made under it |
| 9 | The live check with the real model is authorized by Xihe Xu (Question 23) | **Not authorized** | Not a gate for writing Step 11. It is a gate for running the module |
| 10 | RC-1, UC-2, RC-2 | Proposed; not approved; not applied | Not gates. U3 is built on the approved rules; `USE_MOST_RECENT_REPORT` stays `False` |
| 11 | The review of U0 after UC-1 by Chengcheng Chen and Jiayi Luo | Open | Not a gate |

The steps are ordered so that a late approval blocks as little as possible: G4 stands before the first step that needs RC-3 (Step 4), and G3 before the first step that needs the new fields (Step 9).

### 0.3 Who Is Asked to Confirm What

| Member | Role | Item | What is to be read |
| --- | --- | --- | --- |
| Chengcheng Chen | Owner of U2 | The U2 rules and code after UC-3 (G2) | Commit `1628379`: `aidlc-docs/construction/u2-evidence/functional-design/business-rules.md` Section 12 (BR-U2-49 to BR-U2-66), the U2 code and tests, the U2 code summary |
| Zheng Kang, Chengcheng Chen, Xihe Xu, Jiayi Luo | Owners of U0 | UC-4 (G3) | U3 `domain-entities.md` Section 2 |
| The team (all four members) | Requirements | RC-3 (G4) | U3 `business-rules.md` Section 15, row RC-3; BR-U3-15 and BR-U3-16 |
| The team (all four members) | Order of the units | The exception of Question 1 C | U3 Functional Design plan, Question 1 and Section 10.5 |
| Jiayi Luo | Owner of U4 | For information: the interface of U3 for U4 | U3 `domain-entities.md` Sections 4 and 6; the notes at the end of `component-methods.md` and `services.md` |
| Xihe Xu | Owner of U3 | This plan (G1); later the authorization of the live check | This file |

### 0.4 Reply Templates

One message for each member is enough: the member copies the blocks that apply and fills in the brackets.

Template A, for Chengcheng Chen (G2):

```text
I, Chengcheng Chen, owner of U2 Evidence, have reviewed change request UC-3 in commit 1628379: Section 12 of the U2 business-rules.md (BR-U2-49 to BR-U2-66) and the changed code and tests of U2.
Decision: [Continue to Next Stage: I approve the U2 rules and code as changed by UC-3] or [Request Changes: ...]
Date and time (UTC): [...]
```

Template B, for each of the four owners of U0 (G3):

```text
I, [name], one of the four owners of U0 Project foundation, have read change request UC-4 (U3 domain-entities.md, Section 2): the value StepKind.ANSWER_CHECK, 6 new fields of ToolCallRecord, and 19 new fields of RunRecord in src/reporttrace/domain.py, all with defaults.
Decision: [I approve UC-4] or [I approve UC-4 with this change: ...] or [I do not approve UC-4, because ...]
Date and time (UTC): [...]
```

Template C, for each member (G4):

```text
I, [name], have read proposal RC-3 (U3 business-rules.md, Section 15): the new wording of FR-3.6 and of US-3.1 AC5. A tool error that the model can correct goes back to the model; a fault of the report library or another failure of the system inside a tool ends the question with a clear error.
Decision: [I approve RC-3; requirements.md and stories.md may be changed as proposed] or [I do not approve RC-3, because ...]
Date and time (UTC): [...]
```

Template D, for each member (the exception of Question 1 C):

```text
I, [name], [agree] or [do not agree] that the U3 Functional Design and the U3 Code Generation plan were prepared before U2 after UC-3 was approved, as an exception to unit-of-work.md Section 4. No U3 code is generated before that approval.
Date and time (UTC): [...]
```

Template E, for Jiayi Luo (information, not an approval):

```text
I, Jiayi Luo, owner of U4, have read the interface of U3 for U4 (U3 domain-entities.md, Sections 4 and 6, and the notes of UC-5): the constructor of QuestionService, the step kind ANSWER_CHECK, the error codes with CONVERSATION_BUSY and CONVERSATION_CLOSED, and closing the iterator of ask when the page disconnects.
[No objection] or [Questions or objections: ...]
Date and time (UTC): [...]
```

### 0.5 How an Approval Is Recorded

An approval is recorded only from the member's own words: in the member's own session, in a review or a commit by the member's account, or as the member's message that Xihe Xu passes on word for word. A message that is passed on is recorded in `audit.md` as passed on, with the name of the member and the way it arrived. The AI records no approval for a member who has not given one, and it does not read silence as agreement.

### 0.6 What Happens When an Approval Arrives, or Does Not

| Item | When it is approved | When it is refused or changed |
| --- | --- | --- |
| G2: U2 after UC-3 | It is recorded; Step 1 may start once G1 is also open | The requested changes to U2 are made first, through the U2 workflow. The U3 rules that depend on the changed parts are revised through "Request Changes" on the U3 design, and this plan is updated before any code |
| G4: RC-3 | `requirements.md` (FR-3.6) and `stories.md` (US-3.1 AC5) are changed as proposed, as a change request of Requirements Analysis recorded in `audit.md`. Step 4 may start | BR-U3-16 is revised through "Request Changes" on the U3 design before Step 4: the failure of a tool would then go back to the model as a tool message. One branch of the tool gate, one row of the error table, and the tests UT-M3 and IT-20 change |
| G3: UC-4 | Step 9 applies it | Nothing in `domain.py` is changed. Steps 9 to 14 cannot be done as designed. Keeping the new fields in a type of U3 and leaving out the `ANSWER_CHECK` step would be a change to the approved design, which Xihe Xu would have to request; it is not planned here |
| Question 1 C | It is recorded | The team decides how to go on; this plan is then checked again |

### 0.7 Decision of Xihe Xu of 2026-12-15T22:09:40Z

The message is recorded complete in `audit.md` under that time. It is recorded as the decision of Xihe Xu and of nobody else.

| Point | Decision | Effect on this plan |
| --- | --- | --- |
| G1 | Xihe Xu approves this plan and instructs to execute the U3 Code Generation directly | Part 2 starts with Step 1 |
| G2, G3, G4 | No approval of Chengcheng Chen (U2 after UC-3), of the other three owners of U0 (UC-4), or of the team (RC-3, the exception of Question 1 C) is on record, and none is recorded. Xihe Xu, as owner of U3 and driver of the repository, decides to generate the code before these approvals are on record. This replaces the part of their answer to Question 1 C that made U3 Code Generation wait for the approval of U2 | The steps are executed in their order without waiting at the gates. The three items stay open and are named as open in every record. UC-4 is applied in Step 9 "at the instruction of Xihe Xu, approval of the other three owners of U0 pending". The `TOOL_FAILURE` branch of Step 4 follows the approved U3 design and stays "under RC-3"; `requirements.md` and `stories.md` are not changed. If a member's later review changes U2, UC-4, or RC-3, the affected code is changed through the workflow (Section 0.6) |
| Live check | Authorized by Xihe Xu: one complete end-to-end round with the key of the local `.env`, at most 30 model calls in all, retries included | Step 11 is extended as written there. The module is run after Step 13 |
| Questions of the live check | Walmart total revenue FY2025; NVIDIA diluted EPS FY2024 to FY2025; Apple's stock price next year; adjusted to the library that is available | Given to the module as cases |
| Demo library | Not on this laptop. A minimal test library may be built; no large download or embedding run | Built with the ingestion command of U1 in `data/live-check` (ignored by Git), with the local embedding model, so that no embedding call goes to the API |
| After the work | The code summary; the real results in `audit.md`; a stop at the final approval of the U3 Code Generation. No push, no start of U4 | Step 14 |

---

## 1. Planning Steps (Part 1)

- [x] Read the approved design artifacts, the story map, and the interfaces of U0, U1, and U2 as they are in commit `beec25f`
- [x] Check the preconditions and the open approvals from the records (Section 0)
- [x] Write the unit context, the build order, and the steps with their files, rules, content, dependencies, interfaces, error handling, tests, and acceptance (Sections 2 to 5)
- [x] Map the 23 acceptance criteria, the 88 rules, and the 89 planned tests to the steps (Sections 6 to 8)
- [x] Validate this file (tables, references, character set)
- [x] Record the plan and the approval prompt in `audit.md`; update `aidlc-state.md`
- [x] Xihe Xu approves this plan or asks for changes (G1): approved 2026-12-15T22:09:40Z
- [ ] The approvals G2, G3, and G4 are on record (Section 0.2). *Not on record. The code is generated before them at the instruction of Xihe Xu of 2026-12-15T22:09:40Z (Section 0.7); this box stays open until the members have answered.*

---

## 2. Unit Context

- **Workspace root:** the repository root. Application code goes under `src/reporttrace/agent/`, tests under `tests/`, and never under `aidlc-docs/`. The structure is the existing one: `src/reporttrace/{package}/`, `tests/unit/{package}/`, `tests/integration/`, `tests/fakes/`.
- **Stories (23 acceptance criteria):** US-2.2 AC4, AC5; US-3.1 AC3 to AC6; US-3.2 AC1, AC2, AC4, AC5; US-4.1 AC1, AC2, AC4; US-5.1 AC1; US-8.1 AC5 to AC7; US-8.2 AC1, AC3; US-9.1 AC1 to AC4. Requirements: FR-2.5, FR-3.2 to FR-3.6, FR-4.1 to FR-4.3, FR-5.1, FR-6.3 to FR-6.5, FR-8.1, FR-8.5 to FR-8.8, FR-9.1 to FR-9.3, FR-10.1, FR-10.2; NFR-2.3, NFR-2.4, NFR-3.2, NFR-3.3, NFR-3.5, NFR-5.2, NFR-6.7 to NFR-6.9.
- **Depends on:** U0 (`domain.py`, `settings.py`, `agent/models.py`, the test fakes); U1 (`CompanyStore`, `FigureStore`, `PassageStore`, `PassageIndex`, the sample library); U2 after UC-3 (`ALL_TOOLS`, `ToolError`, `LibraryFault`, `AgentContext`, `EvidenceRecord`, `AgentAnswer`, `AnswerChecker`).
- **Used by:** U4 (`QuestionService`, `ConversationRegistry`, `RunLogWriter`, the events, and the error codes; `domain-entities.md` Section 4).
- **No new dependency:** `langchain`, `langgraph` (installed with `langchain`), `pydantic`, and `hypothesis` are already there. `pyproject.toml` is not changed.
- **Files of other units that U3 changes:** `src/reporttrace/domain.py` and `tests/unit/test_domain.py` (Step 9, only under UC-4), and `tests/unit/test_fakes.py` (one test added in Step 1). Nothing else: no file of `tools/`, `storage/`, or `ingestion/`, not `agent/context.py`, `agent/answer_schema.py`, `agent/checking.py`, or `agent/models.py`, and not `tests/fakes/fake_model.py`.
- **Always:** every automated test is offline; no paid call is made; RC-1 stays off; no key, authorization header, endpoint credential, or SEC contact string is written to a log.

---

## 3. How the Code Shows an Agent, and What Is Left Out

### 3.1 Agent Behaviour

| Capability | Where it comes from | Shown by |
| --- | --- | --- |
| Decisions of its own | One `create_agent` loop. Code never chooses a tool or an order (BR-U3-4). The only fixed sequence is the service's: attempt, check, at most one second attempt, check | IT-1, IT-2, IT-11; no branch on the question text anywhere in `src/` |
| Tool calls in several steps | The loop runs until the model answers. Calls of one message run in the model's order (BR-U3-11) | IT-1, IT-23, UT-M4 |
| Retrieval that follows the results | The prompt asks to plan, to search again with other words, to read the section, and to search each selected year (BR-U3-72, BR-U3-73) | IT-2, IT-11, UT-P2, UT-P6 |
| Financial calculation | Every change, ratio, and total comes from `calculate`; a number without a source is removed by the check (BR-U3-24, BR-U3-86) | IT-1, IT-18, IT-28, IT-34 |
| Verification against the evidence | The U2 check after each attempt, with its own step (BR-U3-33) | IT-12, IT-14, UT-Q1 |
| Correction of its own errors | A tool error goes back to the model (BR-U3-14); a repeated call is refused with a reason, and a justified new try runs (BR-U3-69, BR-U3-87); a failed check starts one second attempt with a message that names each failure (BR-U3-34, BR-U3-35) | IT-4, IT-33, UT-M9, IT-12, IT-21, IT-27 |
| Work within the budget | 10 calls shared by both attempts; an answer at the limit; the core of the question first (BR-U3-6 to BR-U3-10, BR-U3-86) | IT-3, IT-30, IT-31, IT-34, UT-M8 |

A scripted model proves the pipeline, not the judgement of GPT-4o. Whether the real model plans, searches each year, and stays within the budget is measured by the live check (Step 11, when authorized) and by the evaluation of U4.

### 3.2 What Is Deliberately Not Built

- No custom graph, planner node, router, or second agent (BR-U3-1).
- No retry logic of our own for model calls; the chat model of U0 already has a timeout of 60 seconds and 2 retries.
- No summarising model call for long conversations; `ContextWindowMiddleware` replaces text and calls no model (BR-U3-50).
- No stored conversations, no eviction, no size bound (BR-U3-42, BR-U3-45).
- No asynchronous variant of `ask` and no asynchronous hooks; U4 calls `ask` from a worker thread.
- No streaming of the answer text (BR-U3-58).
- No configuration system: the fixed values are module constants, and `tool_call_limit` is the only argument that changes behaviour.
- No general event bus or plug-in layer: the three tool events are plain dictionaries.

Size, as a guide and not a target: 8 source modules of about 1,400 to 1,700 lines in all, 3 test-support files, and 10 test files.

### 3.3 Details That the Design Leaves to the Code

These refine the design and contradict none of its rules. They are listed so that Xihe Xu can check them with the plan; the code summary of Step 14 records them.

| No. | Detail | Decision | Reason |
| --- | --- | --- | --- |
| 1 | How the gate knows the time of a call (`at_ms`, `duration_ms`) | `ToolGateState` gets one more field, `started`, the clock value at the start of the question | The gate stamps its own events; the service does not guess the time from the moment an event arrives |
| 2 | How the gate learns that the conversation was closed (BR-U3-78) | `ToolGateState` gets a function `closed()` from the service, which returns `conversation.closed`. The gate treats "closed" like the stop flag | Without it, a call of the same batch could start between the `clear` and the next stream event that the service reads |
| 3 | "The lock of the conversation" (BR-U3-11, BR-U3-13) | `Conversation` gets the field `tool_lock`, a `threading.Lock` | The entity table of the design names the lock only in the rules |
| 4 | The key of a repeated call (BR-U3-69) | The tool name and the arguments as JSON with sorted keys. Every string is stripped, its white space is collapsed, and it is case-folded. Lists keep their order | "Without regard to case and white space", and the order of operands matters |
| 5 | The evidence IDs of the retry message (Section 14.1: grouped, at most 40, the most recent first) | Calculations first, then figures, then passages; in each group the most recent first; 40 in all | Calculations and figures are few and are what a failed number needs |
| 6 | `{year}` in the message of `LIBRARY_FAULT` | The fiscal year of the call that failed; "a selected" when that call has none | The message must never be empty or wrong |
| 7 | The summary of an unreadable answer (Section 14.2) | From `StructuredOutputValidationError.source`: for a `ValidationError` of pydantic, the field path and the message of up to 5 errors; otherwise the type name and the message. Cut to 300 characters | The design asks for field paths and messages |
| 8 | An attempt that ends without an answer and without an exception | It is handled as an unreadable answer, with the summary "no answer was returned" | BR-U3-34 names this case without a wording |
| 9 | What Python logging may say | The type of an exception and the run ID, never the text of an exception | The text of a provider error could hold a credential (Question 22) |
| 10 | Tests beyond the 89 of the design | Five small tests: UT-R1 (the recording fake), UT-F1 (`build_agent`), UT-D1 (the defaults of UC-4), UT-V1 and UT-V2 (the live check without a network) | Each new file needs a test to reach the coverage of NFR-6.7 |

---

## 4. Build Order

| Step | Creates or changes | Imports from U3 | Gate before it |
| --- | --- | --- | --- |
| 1 | `tests/fakes/recording_model.py` | none | G1, G2 |
| 2 | `agent/prompts.py` | none | |
| 3 | `agent/steps.py` | none | |
| 4 | `agent/middleware.py` | `steps` | G4 |
| 5 | `agent/factory.py` | `middleware` | |
| 6 | `agent/conversations.py` | none | |
| 7 | `agent/run_log.py` | none | |
| 8 | Property tests | the modules above | |
| 9 | `domain.py` (UC-4) | none | G3 |
| 10 | `agent/service.py` | all modules above | |
| 11 | `agent/live_check.py` | `service`, `conversations`, `run_log` | |
| 12 | Integration tests | all | |
| 13 | The checks | all | |
| 14 | The code summary and the records | none | |

The ten items of the request of 2026-12-15T21:39:00Z and their steps:

| Item of the request | Step |
| --- | --- |
| 1. `prompts.py` | 2 |
| 2. `middleware.py` | 4 |
| 3. `factory.py` | 5 |
| 4. `steps.py` | 3 |
| 5. `conversations.py` | 6 |
| 6. `run_log.py` | 7 |
| 7. `service.py` | 10 |
| 8. `live_check.py` | 11 |
| 9. Changes to shared data structures | 9 |
| 10. Unit, integration, and property-based tests | Unit tests in Steps 1 to 7 and 9 to 11, each with its module; property tests in Step 8; integration tests in Step 12; all checks in Step 13 |

**Rule for every step.** A step is done, and its box is marked in the same interaction, when its files exist as described, `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy src` are clean, the tests named in the step pass, and all earlier tests still pass. No test is removed, skipped, or weakened to reach this, and no `type: ignore` is added in `src/`.

---

## 5. Steps (Part 2)

- [x] **Step 1: The recording fake model** *Done 2026-12-15: tests/fakes/recording_model.py created; UT-R1 added to tests/unit/test_fakes.py and passes.*
  - **Files.** Create `tests/fakes/recording_model.py`. Add one test to `tests/unit/test_fakes.py`. `tests/fakes/fake_model.py` is not changed.
  - **Design.** BR-U3-2; logic model Section 13 ("a new recording fake"); facts F1 and F2 of the Functional Design plan.
  - **Content.** `RecordingModel`, a subclass of `FakeToolCallingModel`. It answers with its scripted items in order. An item is a model message, an exception (raised when its turn comes, for the model failures of IT-5 and IT-22), or a function that returns a message (so that a test can hold a call until an event is set). For each call it records the names of the bound tools, the bound response format with its `strict` flag and schema name, and the messages that were sent. Helpers: `tool_calls(...)` builds a model message with one or several tool calls; `answer_message(answer)` builds the final message whose text is the JSON of an `AgentAnswer`; `text_message(text)` builds an unreadable answer.
  - **Depends on.** U0 `FakeToolCallingModel`; U2 `AgentAnswer`.
  - **Interface.** `RecordingModel(items)`, `.calls` (a list of records with `tools`, `strict`, `schema_name`, `messages`).
  - **Errors.** When the script is used up, it raises an `AssertionError` that names the number of the call, so that a test with a wrong script fails with a clear reason.
  - **Tests and acceptance.** UT-R1: the items come back in order; a scripted exception is raised; the bound tools, the strict schema, and the messages of each call are recorded. Done when UT-R1 passes and the 564 earlier tests pass unchanged.

- [x] **Step 2: `prompts.py`** *Done 2026-12-15: prompts.py and test_prompts.py created; UT-P1 to UT-P6 pass (10 test functions); the prompt equals the text of the design, checked by a test.*
  - **Files.** Create `src/reporttrace/agent/prompts.py` and `tests/unit/agent/test_prompts.py`.
  - **Design.** Business rules Sections 13 and 14; BR-U3-19 to BR-U3-31 (the facts block and the rules that the prompt states), BR-U3-35, BR-U3-49, BR-U3-72 to BR-U3-77, BR-U3-86, and the prompt wording of BR-U3-69 and BR-U3-87; logic model Section 9.
  - **Content.**
    - `SYSTEM_PROMPT`: the fixed text of Section 13.1, word for word.
    - `QuestionFacts` (frozen dataclass: `ticker`, `company_name`, `year_labels`, `is_comparison`, `line_items`) and `build_facts(selection, companies, figures)`.
    - `render_system_prompt(facts, calls)`: the fixed text, then the facts block of Section 13.2, with the "none" line when `calls` is 0.
    - `build_retry_message(failures, evidence, calls_left)`: Section 14.1, with the words and the hint of each of the 10 reasons, the failed text cut to 200 characters, the evidence IDs (Section 3.3, detail 5), and the budget sentence.
    - `build_format_retry_message(summary, calls_left)`: Section 14.2, the summary cut to 300 characters.
    - `render_checked_answer(answer)`: Section 14.3; empty parts are left out; for a scope other than `answered`, only notes and suggestions.
  - **Depends on.** U0 `Selection`, `CheckFailure`, `CheckedAnswer`; U1 `CompanyStore`, `FigureStore`; U2 `EvidenceRecord`. No module of U3.
  - **Interface.** Pure functions that return text. `build_facts` is the only one that reads a store.
  - **Errors.** `build_facts`: when the company is not found or cannot be read, the ticker stands for the name and the labels are `FY{year}` (BR-U3-21); the same for a selected year that the store does not list. A failure to read the line items is not hidden: it ends the question with `INTERNAL_ERROR` in the service. A check reason that is not one of the 10 gets a general sentence, so that a reason added to U2 later cannot break the message.
  - **Tests and acceptance.** UT-P1 to UT-P6. They compare whole lines of the prompt and of the messages with the design, so a changed wording is seen. Supports US-5.1 AC1, US-8.1 AC5, US-8.2 AC1, US-3.2 AC1, and US-9.1 AC1 to AC4.

- [x] **Step 3: `steps.py`** *Done steps.py and tests/unit/agent/test_steps.py written; 9 tests pass (UT-S1 to UT-S7); ruff and mypy clean.*
  - **Files.** Create `src/reporttrace/agent/steps.py` and `tests/unit/agent/test_steps.py`.
  - **Design.** BR-U3-53 to BR-U3-56; business rules Section 9 (every template); domain-entities Section 3.4; logic model Section 4.
  - **Content.**
    - The three tool events as typed dictionaries with their constructors: `tool_started`, `tool_finished`, `tool_refused`.
    - `describe_tool_call(name, arguments, evidence)`: the kind (`SEARCH`, `READ_SECTION`, `FIGURE_LOOKUP`, `CALCULATION`), the description by the templates of Section 9, and the fiscal year or `None`. The names and years of a calculation come from the figures that its operand IDs name in the evidence record; otherwise the general template is used.
    - `describe_tool_error(code, arguments)`: the wording of each code, with `REPEATED_CALL`, `UNKNOWN_TOOL`, and the general wording for `INVALID_ARGUMENTS` and unknown codes.
    - `describe_limit()`, `describe_second_attempt(reason, calls_left)` (three cases), `describe_check(attempt)` (two cases). They return text only; the service sets the kind, so this module does not need UC-4.
    - `clean_text(text)`: white space collapsed, quotation marks and control characters removed, cut at a word end after 80 characters with `...`.
    - `returned_ids(text)`: the evidence, figure, and calculation IDs in a tool result, each once, in order.
    - `blocked_calls(update, model_message)`: the blocked calls of a limit update, with name and arguments from the model message.
    - `token_usage(message)`: a `TokenUsage` from `usage_metadata`, or zeros.
    - `StepRecorder(started)`: numbers the steps from 1 and sets `elapsed_ms` (BR-U3-55).
  - **Depends on.** U0 `Step`, `StepKind` (the seven values of today), `TokenUsage`, the ID patterns; U2 `EvidenceRecord`; LangChain message types.
  - **Interface.** Pure functions and one small recorder. No I/O.
  - **Errors.** No function raises for arguments of a wrong type or a missing key: a description must never end a question. Such a call gets the general wording. No description holds an evidence ID.
  - **Tests and acceptance.** UT-S1 to UT-S7 (UT-S8 is in Step 8). Supports US-4.1 AC1 and AC2.

- [x] **Step 4: `middleware.py`** (gate G4: RC-3 decided) *Done middleware.py and tests/unit/agent/test_middleware.py written; 15 direct-hook tests pass (UT-M1, M2, M3, M6, M9, M11, M12 and the list of BR-U3-12); ruff and mypy clean. Gate G4 (RC-3) is still open: the TOOL_FAILURE branch is the one function tool_failure(). Live probe of BR-U3-9 on 2026-12-15: the provider accepts a request without tools (1 model call).*
  - **Files.** Create `src/reporttrace/agent/middleware.py` and `tests/unit/agent/test_middleware.py`.
  - **Design.** BR-U3-6 to BR-U3-16, BR-U3-50, BR-U3-69 to BR-U3-71, BR-U3-78, BR-U3-83, BR-U3-87; logic model Sections 5 and 6; domain-entities Sections 3.5 and 3.6; facts F3 to F5 and F7 of the Functional Design plan and R1 to R5 of its Section 9.2.
  - **Content.**
    - Exceptions `ToolFailure(tool_name, call_id, exception_type, message)`, `ModelCallFailed(exception_type, message)`, `QuestionStopped`.
    - `SeenCall` (returned IDs, error code, missing sources) and `ToolGateState` (`limit`, `counted`, `seen`, `stop`, and the two fields of Section 3.3).
    - `AnswerAtLimitMiddleware(run_limit)`: before a model call, `tools=[]` when the run limit is 0 or the run count of `ToolCallLimitMiddleware` (`run_tool_call_count`, key `__all__`) is above the limit (BR-U3-9).
    - `ContextWindowMiddleware(full_questions=2)`: in the request only, a tool result older than the previous question (the questions are the messages whose ID starts with `q-`) is replaced by the text of BR-U3-50.
    - `ModelCallGuardMiddleware`: a failure of the model call becomes `ModelCallFailed`; `StructuredOutputValidationError` passes unchanged.
    - `ToolGateMiddleware(lock, state)`: the order of logic model Section 5, under the lock: stop or closed, then the limit guard, then count, then the repeat check with the rule of the justified new try (BR-U3-87, read from the evidence record of the run context), then the unknown tool, then run. It writes the events of Step 3.
    - `build_middleware(run_limit, tool_lock, gate_state)`: the five middleware in the order of BR-U3-12.
  - **Depends on.** `steps` (events, `returned_ids`); U2 `ToolError`, `LibraryFault`, `AgentContext`; LangChain `AgentMiddleware`, `ToolCallLimitMiddleware`, `StructuredOutputValidationError`.
  - **Interface.** `build_middleware(...)` returns the list for `create_agent`. The hooks are the synchronous `wrap_model_call` and `wrap_tool_call`.
  - **Errors.** One table for the tool gate:

    | What happens in the call | What the gate does | Counted |
    | --- | --- | --- |
    | The stop flag is set or the conversation is closed | Raises `QuestionStopped`; no tool runs | No |
    | `counted` already equals the limit | Limit message as an error tool message; `tool_refused` with `LIMIT_GUARD` | No |
    | A repeat whose result cannot differ | `REPEATED_CALL` message; `tool_refused`; the evidence is unchanged | Yes |
    | A tool name that does not exist | LangChain's error message; `tool_refused` with `UNKNOWN_TOOL` | Yes |
    | The tool returns a result | The result as it is; `tool_finished` with `ok` and the returned IDs | Yes |
    | `LibraryFault` (tested first) | Raised again | Yes |
    | Another `ToolError` | `{code}: {message}` as an error tool message; `tool_finished` with `error` | Yes |
    | Arguments that do not fit the tool | LangChain's error tool message; `tool_finished` with `INVALID_ARGUMENTS` | Yes |
    | Any other exception | `ToolFailure`, raised from the original (BR-U3-16, under RC-3). This branch is one function, so that another decision on RC-3 changes one place | Yes |

    The model hooks: an exception of `AnswerAtLimitMiddleware` or `ContextWindowMiddleware` is not caught by the guard and becomes `INTERNAL_ERROR` in the service (BR-U3-12).
  - **Tests and acceptance.** The tests that call one hook with a hand-made request: UT-M1, UT-M2, UT-M3, UT-M6, UT-M9, UT-M11, UT-M12. (UT-M4, UT-M5, UT-M7, and UT-M10 need the agent loop and are in Step 5; UT-M8 is in Step 8.) Supports US-3.1 AC3 to AC5 and US-3.2 AC1.

- [x] **Step 5: `factory.py`** *Done factory.py, tests/unit/agent/test_factory.py (UT-F1, 2 tests), tests/fakes/question_service.py (run_attempt) written; the loop tests UT-M4, M5, M7, M10 added to test_middleware.py (9 tests); 26 tests of both files pass; ruff and mypy clean.*
  - **Files.** Create `src/reporttrace/agent/factory.py` and `tests/unit/agent/test_factory.py`; extend `tests/unit/agent/test_middleware.py`.
  - **Design.** BR-U3-1 to BR-U3-3, BR-U3-5, BR-U3-11, BR-U3-12; domain-entities Section 6 (the signature).
  - **Content.** `build_agent(model, checkpointer, *, run_limit, system_prompt, tool_lock, gate_state)`: one call of `create_agent` with `ALL_TOOLS`, the system prompt, `build_middleware(...)`, `context_schema=AgentContext`, the checkpointer, and `response_format=ProviderStrategy(AgentAnswer, strict=True)`. `run_config(thread_id)`: the thread ID, `max_concurrency=1`, `recursion_limit=100`. `STREAM_MODES = ["updates", "custom"]`.
  - **Depends on.** `middleware`; U2 `ALL_TOOLS`, `AgentContext`, `AgentAnswer`; LangChain `create_agent`, `ProviderStrategy`; LangGraph `InMemorySaver`.
  - **Interface.** `build_agent` returns the compiled agent, with the return type that LangChain declares. The service calls it once for each attempt.
  - **Errors.** None of its own. A wrong argument fails at once inside `create_agent`, before a model call.
  - **Tests and acceptance.** UT-F1: the agent has the four tools, the strict `AgentAnswer` schema, and the five middleware in order. Through the agent loop, with the sample library and the recording fake: UT-M4 (calls of one message run one at a time, in order), UT-M5 (no tools at limit 0 and after a blocked call; the schema stays bound), UT-M7 (the guard is the innermost hook), UT-M10 (a tool name that does not exist). Supports US-3.1 AC4 and US-8.1 AC6.

- [x] **Step 6: `conversations.py`** *Done conversations.py and tests/unit/agent/test_conversations.py written; 14 tests pass (UT-C1 to UT-C8, UT-C10, UT-C11); ruff and mypy clean.*
  - **Files.** Create `src/reporttrace/agent/conversations.py` and `tests/unit/agent/test_conversations.py`.
  - **Design.** BR-U3-40 to BR-U3-46, BR-U3-78, BR-U3-79 (the deletion), BR-U3-84; domain-entities Sections 3.1, 3.2, and 3.5; logic model Section 10.
  - **Content.** `Conversation` (the fields of Section 3.1 and `tool_lock`); `ConversationBusy(conversation_id)`; `ConversationRegistry(checkpointer)` with `resolve`, `start_question`, `finish_question`, `close`, `get`, and `clear`, all under one lock of the registry. IDs are `uuid4().hex`, and the thread ID differs from the conversation ID. `start_question` sets the holder as its last action. `finish_question` releases only for the holder and deletes a closed conversation. `close` marks, removes the ID, and deletes at once when the conversation is idle.
  - **Depends on.** U0 `Selection`; U2 `EvidenceRecord`; LangGraph `InMemorySaver.delete_thread`. No module of U3.
  - **Interface.** As in domain-entities Section 3.2. `Selection` already stores its years in ascending order, so "the same selection" is equality of two `Selection` values.
  - **Errors.** `ConversationBusy` when another run holds the conversation. A `finish_question` with another run ID changes nothing and is reported through Python logging. If `delete_thread` raises, the entry is still removed, so the ID can never be resolved again, and the failure is reported through Python logging. An unknown ID in `clear` does nothing.
  - **Tests and acceptance.** UT-C1 to UT-C8, UT-C10, UT-C11 (UT-C9 is in Step 8). Supports US-2.2 AC4 and AC5 and US-3.2 AC4 and AC5.

- [x] **Step 7: `run_log.py`** *Done run_log.py and tests/unit/agent/test_run_log.py written; 9 tests pass (UT-L1 to UT-L5); ruff and mypy clean.*
  - **Files.** Create `src/reporttrace/agent/run_log.py` and `tests/unit/agent/test_run_log.py`.
  - **Design.** BR-U3-59 to BR-U3-64; domain-entities Section 3.8; logic model Section 11; Question 22.
  - **Content.** `RunLogWriter(log_dir, secrets=())` with `write(record)` and `path_for(day)`. `encode(value)`: a dataclass as an object, an enum by its value, a `Decimal` as a string, a date as ISO 8601, dictionary keys as strings, lists and tuples as lists; it works on any dataclass, so it does not need UC-4. `scrub(text)`: each secret, and any `Authorization` or `Bearer` value, becomes `***`; it is applied to every string of the encoded record, keys included. The line is appended under a lock to `runs-{YYYY-MM-DD}.jsonl`, by the UTC date of `started_at`.
  - **Depends on.** U0 `RunRecord`. No module of U3. It never imports `Settings`: the caller passes the strings to scrub.
  - **Interface.** `write(record) -> None`. The folder is made when it is missing.
  - **Errors.** `write` never raises. A failure to encode or to write is reported through Python logging with the type of the exception only. A `started_at` that cannot be read gives the file of the current UTC day. An empty secret is ignored, so that `***` is not put between all characters.
  - **Tests and acceptance.** UT-L1 to UT-L5. Supports US-8.2 AC3 and FR-10.2.

- [x] **Step 8: Property-based tests** *Done UT-S8, UT-M8, UT-C9 added and pass (hypothesis, 100 examples each; UT-M8 runs the real agent loop in about 5 s). UT-S8 found that a text could hold an ID inside a longer token (A-FY0000-0000-00000): clean_text now removes everything that looks like an ID; the case is kept as a fixed test. Fixed cases of the budget edges are kept beside UT-M8.*
  - **Files.** Extend `tests/unit/agent/test_steps.py`, `test_middleware.py`, and `test_conversations.py`.
  - **Design.** NFR-6.8; BR-U3-6, BR-U3-7, BR-U3-40, BR-U3-56, BR-U3-69, BR-U3-70; logic model Section 6.
  - **Content.**
    - UT-S8: for any tool name and any arguments (text with control characters, quotation marks, long text, IDs, wrong types), a description holds no evidence ID and no control character and is at most 200 characters long.
    - UT-M8: for any scripted batches of calls over two attempts, drawn from valid calls, repeats, error calls, and unknown tools: at most 10 calls are counted, at most 10 tools run, the limit of the second attempt is 10 minus the calls counted in the first, and the limit guard is never used. It runs the real agent loop on the sample library, built once for the module.
    - UT-C9: for any sequence of selections and conversation IDs, `resolve` never returns a conversation with another selection.
  - **Depends on.** Steps 1 to 6; `hypothesis`.
  - **Interface.** Tests only.
  - **Errors.** A failing example is kept as a fixed regression test in the same file. `deadline=None` for UT-M8, because it runs a graph; the number of examples is not lowered to make a failure disappear.
  - **Tests and acceptance.** The three properties pass. Supports US-3.1 AC3 and US-8.1 AC5.

- [x] **Step 9: Shared data structures, change UC-4** (gate G3: UC-4 approved by the four owners of U0) *Done UC-4 applied in src/reporttrace/domain.py (StepKind.ANSWER_CHECK; 6 new fields of ToolCallRecord; 19 new fields of RunRecord, all with defaults); UT-D1 added to tests/unit/test_domain.py (21 tests of the file pass, none changed); section 8 'Change UC-4' appended to the U0 domain-entities.md. Gate G3 is still open: applied at the instruction of Xihe Xu of 2026-12-15T22:09:40Z; the approval of the other three owners of U0 is pending.*
  - **Files.** Change `src/reporttrace/domain.py`. Add tests to `tests/unit/test_domain.py`. Append the section "Change UC-4" to `aidlc-docs/construction/u0-project-foundation/functional-design/domain-entities.md`, as UC-1 did.
  - **Design.** Domain-entities Section 2; BR-U3-53, BR-U3-61, BR-U3-62, BR-U3-85, BR-U3-88; Questions 18 and 22.
  - **Content.** `StepKind.ANSWER_CHECK = "answer_check"`. `ToolCallRecord`: 6 new fields (`call_id`, `attempt`, `status`, `error_code`, `started_ms`, `duration_ms`). `RunRecord`: 19 new fields (`log_version`, `run_id`, `finished_at`, `model`, `status`, `error_code`, `executed_tool_calls`, `repeated_tool_calls`, `blocked_tool_calls`, `budget_used`, `model_calls`, `second_attempt_reason`, `output_errors`, `failures_per_attempt`, `removed_statement_count`, `anomalies`, `faults`, `question_length`, `conversation_reset`). Types and defaults as in the tables of Section 2.
  - **Depends on.** Nothing in U3. The approval of UC-4.
  - **Interface.** Every new field has a default and stands after the fields of today, so every call that builds these types today keeps working. The types stay frozen.
  - **Errors.** None; these are plain data. The values of `status` are not checked by the type; the service is their only producer.
  - **Tests and acceptance.** UT-D1: the seven earlier step kinds are unchanged and the new one exists; a `ToolCallRecord` and a `RunRecord` built as today have the documented defaults; each new field can be set. No existing test is changed.

- [x] **Step 10: `service.py`** *Done service.py written; tests/unit/agent/test_service.py has 27 tests (UT-Q1 to UT-Q13), all pass three runs in a row; service.py coverage 97% from these tests alone; ruff and mypy clean*
  - **Files.** Create `src/reporttrace/agent/service.py`, `tests/fakes/question_service.py`, and `tests/unit/agent/test_service.py`.
  - **Design.** Logic model Sections 3, 4, 7, 8, and 11; BR-U3-3, BR-U3-5, BR-U3-7, BR-U3-10, BR-U3-17, BR-U3-18, BR-U3-20, BR-U3-21, BR-U3-32 to BR-U3-39, BR-U3-46 to BR-U3-48, BR-U3-51, BR-U3-52, BR-U3-55, BR-U3-57 to BR-U3-59, BR-U3-61, BR-U3-62, BR-U3-78 to BR-U3-85, BR-U3-88; business rules Section 11; domain-entities Sections 3.7 and 4.
  - **Content.**
    - `ERROR_MESSAGES`: the eight codes of Section 11 with their fixed texts; the limit of 1,000 characters.
    - `QuestionRun`: the state of one request, in the groups of domain-entities Section 3.7.
    - `QuestionService.__init__` with the signature of domain-entities Section 4, and `clear(conversation_id)`.
    - `ask(request)`: the outline of logic model Section 3.2. Its first statement makes the run. The body runs the twelve steps of Section 3.1 and maps every exception to an outcome. `finish` is called before the final event is yielded, and again in a `finally` block, where it has no effect for a finalized run and cancels a run whose generator was closed.
    - One attempt: build the agent, stream with `run_config` and `STREAM_MODES`, and handle each chunk as in logic model Section 4. `conversation.closed` is read before each chunk and before the answer is built.
    - `finish(run, outcome)`: the table of Section 3.2. It is the only writer of the log line and the only releaser.
    - The roll-back: the five steps of logic model Section 7 (stop flag, close the stream, empty update, removal by ID, the evidence copy), and the deletion of the conversation when one of them raises.
    - The cleaning of the thread after an answer: one update (logic model Section 8).
    - The `RunRecord`: every field of UC-4, with the four counts of BR-U3-88 and `removed_statement_count` of BR-U3-62.
    - `tests/fakes/question_service.py`: `make_service(library, items, ...)` builds a service on a sample or custom library with the recording fake, an `InMemorySaver`, and a run log in `tmp_path`; `read_log(...)` reads the lines; a store wrapper that waits for an event holds a tool call open, so that the tests of cancel, busy, and close need no sleep.
  - **Depends on.** Steps 2 to 7 and 9; U0 events and settings types; U1 stores; U2 `AnswerChecker`, `AgentContext`, `EvidenceRecord`, `LibraryFault`.
  - **Interface.** Input: `QuestionRequest`. Output: an iterator of `StepEvent`, then exactly one `AnswerEvent` or `ErrorEvent`. `ask` raises for no question; closing the iterator cancels the question.
  - **Errors.** The mapping of logic model Section 7:

    | Cause | Code | Roll-back | Status in the log |
    | --- | --- | --- | --- |
    | Empty or too long question | `INVALID_QUESTION` | Nothing to roll back; no conversation is touched | `error` |
    | `ConversationBusy` | `CONVERSATION_BUSY` | Nothing; nothing is released | `error` |
    | `ModelCallFailed`, in either attempt | `MODEL_ERROR` | Yes | `error` |
    | An unreadable or missing answer in attempt 1 | none: the second attempt starts | No | |
    | The same in attempt 2 | `ANSWER_FORMAT_ERROR` | Yes | `error` |
    | `LibraryFault` | `LIBRARY_FAULT` | Yes | `error` |
    | `ToolFailure` (under RC-3) | `TOOL_FAILURE` | Yes | `error` |
    | The conversation is closed while the question runs | `CONVERSATION_CLOSED` | The conversation is deleted at release | `cancelled` |
    | Any other exception, with the recursion guard | `INTERNAL_ERROR` | Yes | `error` |
    | The generator is closed before the end | `CANCELLED`, in the log only | Yes | `cancelled` |
    | The roll-back raises | The code of the first failure | The conversation is deleted; `conversation_reset=true` | as the first failure |
    | The cleaning raises | none: the checked answer is shown | The conversation is closed and deleted at release; `conversation_reset=true` | `answered` |

    No event holds the text of an exception, a path, or a setting. The text goes to the run log only, scrubbed and cut to 300 characters.
  - **Tests and acceptance.** UT-Q1 to UT-Q13. Supports US-3.1 AC6, US-3.2 AC1, US-4.1 AC4, US-8.1 AC5 to AC7, and US-8.2 AC3.

- [x] **Step 11: `live_check.py`** *Done live_check.py written (cases file, budget of model calls with refusal before a call or a retry is sent); tests/unit/agent/test_live_check.py has 21 tests (UT-V1, UT-V2, budget, cases, building without a call), all pass; live_check.py coverage 94%; ruff and mypy clean. The module is run after Step 13*
  - **Files.** Create `src/reporttrace/agent/live_check.py` and `tests/unit/agent/test_live_check.py`.
  - **Design.** BR-U3-65 to BR-U3-68; Question 23.
  - **Content.** `main(argv)`. Without `--confirm-live` it prints what it would do (the three questions, the selection, the upper bound of about 30 model calls) and calls nothing. With the flag it loads the settings, stops with a clear message when the demo library is missing, builds the real model and one `QuestionService`, asks the three fixed questions of BR-U3-66, prints each event, and writes the run log. For BR-U3-68 it asks the comparison once more through a service with `tool_call_limit=1`, so that a call is blocked, and reports whether the provider accepted the request without tools. *Changed with the instruction of 2026-12-15T22:09:40Z:* the cases can also be given in a JSON file (`--cases`): each case has a name, a ticker, the fiscal years, the questions of one conversation in order, and a tool-call limit; the three questions of BR-U3-66 stay the default. A budget of model calls is enforced (`--max-model-calls`, default 30): every model call and every retry of the API client is counted, a case is not started when the budget is used up, and a call beyond the budget is refused before it is sent. For each question the module prints the steps, the shown answer with its sources, the result of each check, the counts of calls, the tokens, and the time.
  - **Depends on.** Steps 6, 7, and 10; U0 `get_settings`, `build_chat_model`, `build_embeddings`; U1 stores. It is no entry of `[project.scripts]`.
  - **Interface.** `uv run python -m reporttrace.agent.live_check --confirm-live`. Exit code 0 when the three questions ended with an answer, 1 otherwise, 2 when the library or the settings are missing.
  - **Errors.** A missing `.env` or library: a message that names what is missing, without any value of a setting. A failure of a question: its code is printed, and the next question is asked. An exception text is scrubbed before it is printed.
  - **Tests and acceptance.** UT-V1: without the flag, nothing is built and the text names the three questions. UT-V2: with a service made from the recording fake, the three questions are asked, the events are printed, and the exit code follows the results. Only the function that builds the real model is not run by tests. **The module itself is not run in this step: it is run only after Xihe Xu has authorized the paid calls** (BR-U3-67), and the result then goes into the code summary.

- [x] **Step 12: Integration tests** *Done tests/integration/test_question_service.py has IT-1 to IT-34 (36 tests, IT-16 for three questions); all pass three runs in a row; shared helpers moved to tests/fakes/question_service.py*
  - **Files.** Create `tests/integration/test_question_service.py`.
  - **Design.** Logic model Sections 6, 12, 13.2, and 13.3; business rules Section 16.4.
  - **Content.** IT-1 to IT-34, each named with its ID. They use the real tools, the real answer check, the sample library or the custom library of UC-3, fake embeddings, and the recording fake with the strict schema. Groups: one year and several steps (IT-1, IT-2, IT-4, IT-23); the limit (IT-3, IT-13, IT-30, IT-31, IT-34); conversations (IT-6 to IT-10, IT-24, IT-32); the check and the second attempt (IT-12, IT-14, IT-15, IT-21, IT-22); scope (IT-16, IT-17); figures that cannot be compared (IT-11, IT-18, IT-27 to IT-29); failures (IT-5, IT-19, IT-20); repeated calls (IT-33); the log and the schema (IT-25, IT-26).
  - **Depends on.** Steps 1 to 11; `tests/fakes/library.py`, `custom_library.py`, `answers.py`.
  - **Interface.** Tests only. No network, no `.env`, no paid call.
  - **Errors.** The failures are produced with real means: a scripted exception of the model, an index without entries for stored text (IT-19), and a store that raises a database error (IT-20). No test waits with `sleep`.
  - **Tests and acceptance.** All 34 pass. Together with the unit tests they cover the 23 acceptance criteria (Section 6).

- [x] **Step 13: The checks** *Done ruff check: All checks passed; ruff format --check: 99 files already formatted; mypy src: no issues in 41 source files; pytest: 723 passed (564 earlier + 159 new), none skipped or xfail, total coverage 98%; new modules: prompts 100%, steps 99%, middleware 99%, factory 100%, conversations 99%, run_log 99%, service 97%, live_check 94%; no eval/exec/compile and no type: ignore in the new modules or in the diff of src; USE_MOST_RECENT_REPORT False; no U1 or U2 file differs from beec25f (only domain.py under UC-4, test_domain.py and test_fakes.py with appended tests); 78 run-log files of the tests (323 lines) hold no test key, base URL, SEC string or Bearer value*
  - **Files.** None changed, except to repair what a check finds.
  - **Design.** NFR-2.4, NFR-3.2, NFR-3.6, NFR-6.7, NFR-6.9; BR-U3-28.
  - **Content.** `uv run ruff check .`; `uv run ruff format --check .`; `uv run mypy src`; `uv run pytest`. Then, read from the results: the coverage of each of the 8 new modules is at least 80%; the 564 tests of before pass unchanged, and the number of tests is 564 plus the new ones; no test is skipped or marked as an expected failure; `src/` has no `eval`, `exec`, or `compile`, and no new `type: ignore`; `find_financial_data.USE_MOST_RECENT_REPORT` is `False` and no U2 file differs from commit `beec25f`; no test reads `.env` or uses the network; the run-log lines written by the tests hold no test key, base URL, or SEC string.
  - **Depends on.** Steps 1 to 12.
  - **Interface.** The results are written into the step line of this plan and into the code summary.
  - **Errors.** A failed check is repaired in the code, not in the check. If a check cannot be made clean, the step stays open and the reason is reported to Xihe Xu.
  - **Tests and acceptance.** The four commands are clean, and each point of the list holds.

- [x] **Step 14: The code summary and the records** *Done code-summary.md created (files, how U4 builds and calls the service, details 1 to 17, results of Step 13, real results of the live check, problems F-1 to F-6, proposals P-1 to P-4, approvals); aidlc-state.md updated; results appended to audit.md; approval prompt logged*
  - **Files.** Create `aidlc-docs/construction/u3-agent-and-question-service/code/code-summary.md`. Update `aidlc-docs/aidlc-state.md` and append to `aidlc-docs/audit.md`.
  - **Design.** Code Generation rule, Steps 12 to 14; domain-entities Sections 4 and 6.
  - **Content.** The files made and changed; how U4 builds and calls the service; the details of Section 3.3; the results of Step 13; what only the live check can confirm (Section 9); the state of every approval. `README.md` is not changed by U3; it is completed in Build and Test.
  - **Depends on.** Steps 1 to 13.
  - **Interface.** Markdown only; no code under `aidlc-docs/`.
  - **Errors.** None.
  - **Tests and acceptance.** The summary names every file of Steps 1 to 12, and the story list of Section 6 is marked. Then the completion message of Code Generation is presented with its two options, and no commit or push is made without the instruction of Xihe Xu.

---

## 6. The 23 Acceptance Criteria

A box is marked in Part 2 when the code and the tests of its criterion exist and pass.

- [x] US-2.2 AC4, a new conversation after a change of selection: Steps 6, 10; UT-C3, UT-C10, IT-9, IT-32
- [x] US-2.2 AC5, changing back also starts a new conversation: Step 6; UT-C4, IT-10
- [x] US-3.1 AC3, searches again, at most 10 steps: Steps 2, 4, 5; IT-1, IT-2, IT-33, UT-M8, UT-M9
- [x] US-3.1 AC4, an answer at the limit, with the note: Steps 4, 5, 10; UT-M5, IT-3, IT-30, IT-31, IT-34
- [x] US-3.1 AC5, a problem in a step does not end the answer: Steps 4, 10; UT-M1 to UT-M3, UT-M10, IT-4, IT-19, IT-20 (BR-U3-15 and BR-U3-16 under RC-3)
- [x] US-3.1 AC6, a clear error after a model failure, no unchecked answer: Steps 4, 10; UT-M7, UT-Q10, UT-Q13, IT-5, IT-22
- [x] US-3.2 AC1, a follow-up uses the earlier turns: Steps 2, 4, 10; IT-6, UT-Q2, UT-M6
- [x] US-3.2 AC2, a follow-up cites earlier evidence: Steps 6, 10; IT-7
- [x] US-3.2 AC4, conversations are gone after a restart: Step 6; IT-8
- [x] US-3.2 AC5, no earlier turns after a change of selection: Steps 6, 10; IT-9, IT-32
- [x] US-4.1 AC1, plain words that name the year and what was looked for: Step 3; UT-S1, UT-S8, IT-1
- [x] US-4.1 AC2, sections, figures, and calculations described the same way: Step 3; UT-S2 to UT-S4, IT-1
- [x] US-4.1 AC4, steps of the second try in the same list: Step 10; IT-12
- [x] US-5.1 AC1, a separate search for each year: Steps 2, 3; UT-P2, UT-P6, IT-11
- [x] US-8.1 AC5, one more try within the shared limit: Steps 2, 4, 10; UT-P3, IT-12, IT-31, UT-M8
- [x] US-8.1 AC6, at the limit the second try uses no new steps: Steps 4, 5; UT-M5, IT-13, IT-30
- [x] US-8.1 AC7, what fails twice is removed, and the rest is shown: Step 10; IT-14
- [x] US-8.2 AC1, every unanswered part is listed: Steps 2, 10; IT-15, IT-27, IT-28
- [x] US-8.2 AC3, removed text only in the log: Steps 7, 10; IT-14, UT-L1
- [x] US-9.1 AC1, advice, forecasts, price targets: Step 2; IT-16
- [x] US-9.1 AC2, stock prices, news, other topics: Step 2; IT-16
- [x] US-9.1 AC3, suggested related questions: Step 2; IT-16
- [x] US-9.1 AC4, a company that is not selected: Step 2; UT-P6, IT-17

---

## 7. The Rules and Their Steps

| Rules | Steps | Main tests |
| --- | --- | --- |
| BR-U3-1 to BR-U3-3 | 1, 5, 10 | UT-F1, IT-26 |
| BR-U3-4 | 2, 10 | IT-1, IT-2, IT-11 |
| BR-U3-5 | 5, 10 | UT-M4, IT-23 |
| BR-U3-6 to BR-U3-8 | 4, 10 | UT-M8, IT-3, IT-12 |
| BR-U3-9 | 4, 5 | UT-M5, IT-13 |
| BR-U3-10 | 10 | IT-3, IT-30 |
| BR-U3-11 to BR-U3-13 | 4, 5 | UT-M4, UT-M7, IT-23 |
| BR-U3-14 to BR-U3-16 | 4, 10 | UT-M1 to UT-M3, IT-4, IT-19, IT-20 |
| BR-U3-17, BR-U3-18 | 10 | IT-19, UT-Q3, UT-Q7 |
| BR-U3-19 to BR-U3-21 | 2, 10 | UT-P1 |
| BR-U3-22 to BR-U3-31 | 2 | UT-P2, UT-P6, IT-16 to IT-18, IT-27 to IT-29 |
| BR-U3-32, BR-U3-33 | 10 | UT-Q1, IT-12 |
| BR-U3-34 to BR-U3-39 | 2, 10 | UT-P3, UT-P4, IT-12, IT-14, IT-21, IT-22 |
| BR-U3-40 to BR-U3-46 | 6, 10 | UT-C1 to UT-C11, IT-8 to IT-10, IT-24 |
| BR-U3-47, BR-U3-48 | 10 | UT-Q2 |
| BR-U3-49 | 2 | UT-P5, IT-6 |
| BR-U3-50 | 4 | UT-M6 |
| BR-U3-51, BR-U3-52 | 10 | UT-Q3, UT-Q4, IT-5 |
| BR-U3-53 to BR-U3-56 | 3, 10 | UT-S1 to UT-S8 |
| BR-U3-57, BR-U3-58 | 10 | UT-Q1, IT-5 |
| BR-U3-59 to BR-U3-64 | 7, 9, 10 | UT-L1 to UT-L5, UT-Q7, UT-Q8, IT-25 |
| BR-U3-65 to BR-U3-68 | 11 | UT-V1, UT-V2; the live check, when authorized |
| BR-U3-69 to BR-U3-71 | 3, 4, 10 | UT-M8 to UT-M10, UT-M12, IT-33 |
| BR-U3-72 to BR-U3-77 | 2 | UT-P2, UT-P6, IT-11, IT-27 to IT-29 |
| BR-U3-78 to BR-U3-80 | 4, 6, 10 | UT-C10, UT-Q9, UT-Q11, UT-Q12, IT-32 |
| BR-U3-81 to BR-U3-85 | 6, 9, 10 | UT-Q8 to UT-Q10, UT-C11 |
| BR-U3-86 | 2, 4, 10 | UT-P6, IT-34 |
| BR-U3-87 | 2, 4 | UT-M9 |
| BR-U3-88 | 9, 10 | UT-Q7, IT-33, IT-34 |

---

## 8. The Tests and Their Steps

| Tests | Number | File | Step |
| --- | --- | --- | --- |
| UT-R1 (new) | 1 | `tests/unit/test_fakes.py` | 1 |
| UT-P1 to UT-P6 | 6 | `tests/unit/agent/test_prompts.py` | 2 |
| UT-S1 to UT-S7 | 7 | `tests/unit/agent/test_steps.py` | 3 |
| UT-M1 to UT-M3, UT-M6, UT-M9, UT-M11, UT-M12 | 7 | `tests/unit/agent/test_middleware.py` | 4 |
| UT-M4, UT-M5, UT-M7, UT-M10 | 4 | `tests/unit/agent/test_middleware.py` | 5 |
| UT-F1 (new) | 1 | `tests/unit/agent/test_factory.py` | 5 |
| UT-C1 to UT-C8, UT-C10, UT-C11 | 10 | `tests/unit/agent/test_conversations.py` | 6 |
| UT-L1 to UT-L5 | 5 | `tests/unit/agent/test_run_log.py` | 7 |
| UT-S8, UT-M8, UT-C9 (properties) | 3 | the three files above | 8 |
| UT-D1 (new) | 1 | `tests/unit/test_domain.py` | 9 |
| UT-Q1 to UT-Q13 | 13 | `tests/unit/agent/test_service.py` | 10 |
| UT-V1, UT-V2 (new) | 2 | `tests/unit/agent/test_live_check.py` | 11 |
| IT-1 to IT-34 | 34 | `tests/integration/test_question_service.py` | 12 |

The 89 tests of the design are all here (55 unit and property tests and 34 integration tests), with 5 new ones: 94 planned tests. A test ID may become several test functions; none is left out.

---

## 9. Risks, and What Only the Live Check Confirms

| No. | Risk | What the plan does |
| --- | --- | --- |
| 1 | The approvals G2, G3, and G4 do not arrive before the deadline of 2026-12-16 | No code is generated without them. The plan, the templates, and the list of Section 0.3 are ready, and Section 0.6 says what each outcome means. A change of Question 1 or of the design is a decision of Xihe Xu and the team, not of the AI |
| 2 | The provider refuses a request without tools after tool messages (BR-U3-9) | Offline, `tools=[]` is verified with the fake model. The live check confirms it with the provider (BR-U3-68). If it fails there, `tool_choice="none"` is the change named in the design, made through "Request Changes" |
| 3 | The real model does not plan, repeats calls, or leaves out a year | The prompt asks for it; the gate refuses repeats; the limit bounds the cost; the check removes what has no source. How well the real model follows the prompt is measured by the live check and by the evaluation of U4 |
| 4 | The owner's review of U2 changes an interface that U3 uses | Section 0.6: the affected rules and steps are revised before code. U3 changes no U2 file, so there is nothing to merge |
| 5 | LangChain or LangGraph behaves differently from the offline probes | Every fact of the probes has a test in this plan: the order of the hooks (UT-M7), the path of an unknown tool (UT-M10), the stop flag in a batch (UT-M11, UT-Q4), and the roll-back with a pending tool result (UT-Q3) |
| 6 | The integration test file becomes large | It has one test for each ID and shared helpers in `tests/fakes/question_service.py`. It is not split, so that each IT number is found in one place |

---

## 10. Approval of This Plan

This plan waits for the approval of Xihe Xu (G1). The approval of the Functional Design of 2026-12-15T21:39:00Z does not cover it. An approval of this plan does not open G2, G3, or G4, and it does not authorize the live check, a commit, or a push.

## 11. Change Request UC-6 (2026-12-15)

Xihe Xu answered the approval prompt of the code with "Request Changes" (audit entry of 2026-12-15T23:28:06Z). The request approved proposals P-1 to P-4 for their U3 part, asked for the further changes of its items 2 to 8, and authorized a second live check with at most 15 more model calls. The steps below carry it out inside U3. No file of U0, U1, U2, or U4 is changed for it. The rules are in Section 18 of the business rules, and the results are in Section 10 of the code summary.

- [x] **Step 15: Offline facts first** *Done 2026-12-15, with no model call: on the live-check library with local embeddings, the Walmart cash-flow figures exist; searches for total revenues do not return the income statement, and read_section of Item 8 does. Probed which answer forms the U2 check accepts for a quoted table number and for a calculation. The search words that find the NVIDIA split passages were confirmed, and so were the update order of the tools node and of the limit update in LangGraph 1.3.3*
  - The forms that pass and fail are in Section 18.2 of the business rules.
- [x] **Step 16: P-3 in `service.py`** *Done: the records of blocked calls and the LIMIT_REACHED step are held until the allowed calls of the same message have run, then released on the tools update; fallbacks before the next model update, at the end of an attempt, when the question ends, and in finish for a cancelled question; the second guard (LIMIT_GUARD) releases at once when nothing is held. ruff and mypy clean*
- [x] **Step 17: The prompt and the retry message (`prompts.py`)** *Done: P-1, P-2, P-4, the check of the evidence before the answer, retrieval that adapts, the cause of a difference between reports, how numbers are written, the facts-block line for a comparison, three hints, and the line on better evidence in the retry message. Section 13.1 of the business rules holds the same text (UT-P2 compares them). No company, ID, or value of the live check is in the prompt (UT-P8)*
- [x] **Step 18: Regression tests** *Done: IT-23 and IT-31 now assert the full order of the log and of the steps; UT-P3 updated for the new hint and line; UT-P7 to UT-P9 added (4 tests); tests/integration/test_question_service_uc6.py added with IT-35 to IT-43 (9 tests)*
- [x] **Step 19: The checks** *Done: ruff check: All checks passed; ruff format --check: 100 files already formatted; mypy src: no issues found in 41 source files; pytest: 736 passed, none skipped or xfail, total coverage 98% (prompts.py 100%, service.py 98%)*
- [x] **Step 20: The second live check (at most 15 model calls)** *Done 2026-12-15T23:44:26Z to 23:44:51Z with --max-model-calls 15 on data/live-check: 15 calls, 0 retries, 1 refused by the budget guard. The Walmart total-revenue question was answered; the cash-flow question stopped at its third model call when the budget ran out; the two NVIDIA questions were not run. 30 of 30 authorized calls are now used. The budget was not raised*
- [x] **Step 21: The records** *Done: business rules (Sections 9, 13.1, 13.2, 14.1, BR-U3-54, new Section 18), business logic model (the stream rows, UT-P7 to UT-P9, IT-35 to IT-43, scenarios), this plan, the code summary (Section 10), aidlc-state.md, and audit.md*

What UC-6 does not do: it changes no rule of U2, does not apply RC-1, records no approval of G2, G3, or G4, does not start U4, and makes no commit or push. The final approval of the code by Xihe Xu is still open.

## 12. Change Request UC-7 (2026-12-16)

Xihe Xu answered the approval prompt after UC-6 with "Request Changes" (audit entry of 2026-12-16T00:34:15Z, "Final U3 Optimization and Acceptance Review"). The request approved P-5, P-6, and P-7, asked for the changes of its items 2 to 5, for a complete offline acceptance run on a read-only copy of the real local library, and for the handoff to U4. It allowed no paid model call. The steps below carry it out inside U3. No file of U0, U1, U2, or U4 is changed for it. The rules are in Section 19 of the business rules, and the results are in Section 11 of the code summary.

- [x] **Step 22: Offline facts first** *Done 2026-12-16, with no model call: read the record of the second live check (13 model calls, 131,755 input tokens, 7 of 10 calls spent on a calculation that was not asked for and its repeats); probed a table reader on the live-check library (2,080 passages, 331 with table rows, 1,371 of 2,862 rows under a heading of fiscal years); confirmed that the answer check of U2 alone accepts another row or another year of the Walmart income statement as total revenues of FY2025, and that it accepts a wrong scale word after a table number (`680,985, in thousands of dollars`)*
- [x] **Step 23: The middleware (`middleware.py`, `factory.py`)** *Done: the IDs of `operand_sources` are compared exactly (BR-U3-98); `AnswerAtLimitMiddleware` renders the system message before every model request with `ToolGateState.remaining()` (BR-U3-99, BR-U3-100); after two refused repeats the tools are taken out for the rest of the attempt (BR-U3-101); `ContextWindowMiddleware` writes each passage out once in a request (BR-U3-102); the two `REPEATED_CALL` messages name what to do instead. Still five middleware in the order of BR-U3-12*
- [x] **Step 24: The table guard (`tables.py`, new)** *Done: reads the rows, the fiscal years of the columns, and the scale note of a table in a passage; adds `table_wrong_row`, `table_wrong_year`, and `table_wrong_scale` to the result of the answer check and removes none (BR-U3-103, BR-U3-104, BR-U3-110); gives the rows of a failed item for the retry message (BR-U3-105). It uses the public number helpers of U2 and changes nothing in U2*
- [x] **Step 25: Plain wording (`wording.py`, new)** *Done: year numbers in gap topics, topics, and suggestions are written in words that follow from the selection; sentences, figures, and quotes are not touched (BR-U3-106)*
- [x] **Step 26: The prompt, the retry message, and the service (`prompts.py`, `service.py`)** *Done: P-5, P-6, P-7, and the five things confirmed for a table number (BR-U3-107 to BR-U3-109); new hints for `unsupported_number`, `unsupported_figure`, `table_wrong_row`, and `table_wrong_year`; the retry message lists the table rows and gives no number of calls; `_check` runs the plain wording, the answer check of U2, then the table guard; the anomaly `repeat stop used`. Section 13.1 of the business rules holds the same prompt text (UT-P2 compares them). No company, amount, or evidence ID is in the prompt or the code (UT-P8 and a scan of `src/reporttrace/agent`)*
- [x] **Step 27: Regression tests** *Done: `test_tables.py` (new, UT-T1 to UT-T10, 55 tests) and `test_wording.py` (new, UT-W1 to UT-W3, 21 tests); UT-M13 to UT-M17 and UT-P10 to UT-P13 (15 tests); `tests/integration/test_question_service_uc7.py` (new, IT-44 to IT-55, 16 tests); `tests/fakes/statements.py` (an invented income statement). 15 older tests asserted a text or a behaviour that this change replaces on purpose (the retry sentence with a number of calls, three hints, the repeat message, the prompt text, the facts line fixed for an attempt, a suggestion with a year that is now shown in words); their assertions were updated to the new behaviour. No test was deleted or skipped, and no check was made weaker: IT-16 and IT-40 still show that a suggestion with an amount is removed*
- [x] **Step 28: Offline acceptance on the real local library (`tests/acceptance/`, new)** *Done: AT-1 to AT-10, 19 tests, on a copy of `data/live-check` whose database is opened read-only, with the recording fake model, the real tools, the real index with local embeddings, and the real answer check. The 8 points of the request are covered (code summary, Section 11.3). 19 passed; no model call and no network call*
- [x] **Step 29: The checks** *Done 2026-12-16T01:28Z, on the final tree: ruff check: All checks passed; ruff format --check: 109 files already formatted; mypy src: no issues found in 43 source files; pytest: 862 passed, none skipped or xfail, total coverage 99% (`tables.py`, `wording.py`, `prompts.py`, and `factory.py` 100%, `middleware.py` 99%, `service.py` 98%). On a machine without the local library the count is 843, because the acceptance folder is not collected there. A first run of the four checks at 01:13Z, before the scale rule of BR-U3-110 was added, gave 846 passed*
- [x] **Step 30: The records** *Done: business rules (BR-U3-9, BR-U3-69, Sections 13.1, 13.2, 14.1, new Section 19), business logic model (Sections 2, 3.1, 5, 6, 13, 15, new Section 13.4), this plan, the code summary (Section 11, with change request UC-8 for the owner of U2 and the U4 integration handoff), aidlc-state.md, and audit.md*

What UC-7 does not do: it makes no paid model call, changes no rule and no file of U2, does not apply RC-1, records no approval of G2, G3, or G4, does not start U4, and makes no commit or push. Change request UC-8 is written for Chengcheng Chen and is not applied. The final approval of the code by Xihe Xu is still open.

## 13. Approval of the U3 Code Generation (2026-12-16)

Xihe Xu, the owner of U3, approved the U3 Code Generation on 2026-12-16T02:05:05Z, for the code as changed by change requests UC-6 and UC-7 (audit entry of that time, with the complete text of the approval). The approval names the architecture, the way the agent decides its own steps, the retrieval, the tool calls, the check of financial data, the conversations over several turns, the error handling, and the test results (862 tests pass, coverage 99%). It leaves the behaviour of the real model after UC-7 to the evaluation.

- [x] **Step 31: The approval is recorded** *Done 2026-12-16: audit.md (the complete text), aidlc-state.md, this plan, and the code summary (Section 12). The history, the change records, and the known limits (code summary Section 11.6; business rules Section 19.3) are kept as they were written*

What this approval does not do: it records no approval of another member. G2 (U2 after UC-3, Chengcheng Chen), G3 (UC-4, the other three owners of U0), and G4 (RC-3, the team) stay open. Change request UC-8 for the owner of U2 stays proposed and not applied. RC-1, UC-2, and RC-2 stay proposed. No budget of model calls is raised. Nothing is committed or pushed.
