# Functional Design Plan: U0 Project foundation

## Purpose

This plan prepares the Functional Design of U0 Project foundation. U0 is owned by all four members together (FU1). It provides what every later unit builds on: the project setup, C1 domain types, C2 settings, `agent/models.py`, the shared test fakes and sample report, and the Cornell API check (`unit-of-work.md` Section 2).

**Inputs:** `unit-of-work.md` (U0), `unit-of-work-story-map.md` (U0 implements no acceptance criterion directly), `component-methods.md` (C1, C2, C6 `models.py`), `requirements.md` (NFR-1.2, NFR-3.2, NFR-3.8, NFR-4.2, NFR-6.1, NFR-6.3, NFR-6.6, NFR-6.9, NFR-6.10, NFR-7.2, NFR-7.3, NFR-7.5), and `tech-env.md`.

**Outputs** (in `aidlc-docs/construction/u0-project-foundation/functional-design/`):

- `business-logic-model.md`: how settings are loaded, how the models are built with their fallbacks, and how the Cornell API check runs
- `business-rules.md`: validation rules of the domain types and the settings, and the rules of the check
- `domain-entities.md`: every C1 domain type with its fields and invariants

U0 has no user interface, so no `frontend-components.md` is created.

---

## 1. Plan Steps

- [x] Analyse the unit definition, the story map, and the component methods for U0
- [x] Write the questions (Section 3)
- [x] Collect the answers to all questions (all A, 2026-12-14T18:07:00Z)
- [x] Analyse the answers for ambiguities; add follow-up questions if needed (no ambiguities; the base URL for Question 2 was supplied on 2026-12-14T18:10:00Z)
- [x] Generate `domain-entities.md`
- [x] Generate `business-rules.md`
- [x] Generate `business-logic-model.md`
- [ ] Present the completion message and wait for explicit approval

---

## 2. Context Found During Analysis

| Fact | Source | Effect on U0 |
| --- | --- | --- |
| The course notebooks call the Cornell gateway with the model names `openai.gpt-4o` and `openai.text-embedding-3-large`. The base URL comes from the environment | Course workbooks 3 and 4 on the team's laptop | The defaults in `tech-env.md` (`gpt-4o`, `text-embedding-3-small`) may not be the names that the gateway accepts (Question 1) |
| `component-methods.md` lists 27 domain types, but U0 implements no acceptance criterion; most types are used only by U2 to U4 | `component-methods.md` C1 | Decide whether U0 defines them all now (Question 3) |
| `tech-env.md` fixes three entry points (`reporttrace`, `reporttrace-ingest`, `reporttrace-eval`); the module name and command of the API check are left to U0 Functional Design | `unit-of-work.md` U0 | Question 5 |
| Construction must finish by December 16, 2026 | `requirements.md` Section 10 | Prefer the smallest design that meets the requirements |

Categories evaluated without a question: **Integration points** (only the Cornell API, used by `models.py` and the check; fixed by `tech-env.md`); **Frontend components** (none in U0).

---

## 3. Questions

### Part A: LLM access

## Question 1

Which model names should be the defaults in `Settings` and `.env.example`?

A) The names that the course gateway accepts in the course notebooks: `LLM_MODEL=openai.gpt-4o` and `EMBEDDING_MODEL=openai.text-embedding-3-large`

B) The gateway prefix with the embedding model of `tech-env.md`: `openai.gpt-4o` and `openai.text-embedding-3-small`. The Cornell API check confirms that the gateway accepts it; if not, change to A

C) The names in `tech-env.md` without a prefix: `gpt-4o` and `text-embedding-3-small`

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2

The base URL of the Cornell API is not a secret. Where should it be written?

A) As the value of `OPENAI_BASE_URL` in `.env.example`, so that each member only copies the file and adds the key. Please write the address after [Answer]:

B) Nowhere in Git; each member writes it in their own `.env`

X) Other (please describe after [Answer]: tag below)

[Answer]: A, https://api.ai.it.cornell.edu

### Part B: Domain model

## Question 3

Which domain types does U0 define in `domain.py`?

A) All 27 types listed in `component-methods.md` C1, with the minimum fields given there. Later units may add fields through their own Functional Design. This keeps one shared file that no unit has to restructure

B) Only the types that U0 and U1 need (`Selection`, `Company`, `FiscalYear`, `Filing`, `Passage`, `Figure`). Each later unit adds its own types

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 4

How strictly is a `Selection` validated when it is created?

A) In the constructor: the ticker is 1 to 5 capital letters; there are 1 to 3 fiscal years, with no repeats; the years are stored in ascending order. An invalid selection raises `ValueError`. Whether the years exist for the company is checked later, by the API (NFR-3.3)

B) No validation in the domain type; only the API validates

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Part C: The Cornell API check

## Question 5

How is the Cornell API check started?

A) As a module, without a fourth entry point: `uv run python -m reporttrace.api_check`

B) As a fourth entry point: `uv run reporttrace-check-api`

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 6

What does the check do when the first embedding attempt fails?

A) It tries the fallbacks of NFR-7.3 in order: the API with `check_embedding_ctx_length=False`, then Chroma's built-in model on the laptop. It prints, for each attempt, passed or failed with the error message (never the key), and finally the setting values to put in `.env` for the first attempt that passed

B) It only reports the failure; the team tries the fallbacks by hand

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Part D: Test fakes

## Question 7

What is the sample 10-K web page in `tests/fakes/`, which U1 to U4 use in their tests?

A) A short page written by the team for the ticker `AAPL` and fiscal year 2025, with the same HTML structure as a real 10-K: a table of contents, Items 1, 1A, 7, and 8, two notes inside Item 8, and some text outside the items. The text is invented and says so in a comment. A matching small financial data file (in the SEC `companyfacts` JSON format) holds a few line items for FY2024 and FY2025

B) A shortened copy of a real Apple 10-K downloaded from EDGAR

X) Other (please describe after [Answer]: tag below)

[Answer]: A
