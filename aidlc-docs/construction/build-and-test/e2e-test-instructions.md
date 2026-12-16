# End-to-End Test Instructions

End to end, a person ticks reports in the library, asks a question, reads the answer with its citations, and opens the passage in the Document Viewer. Three levels check this path, from the most automatic to the most real.

## Level 1: Page Tests (automated, offline)

The real page (`src/reporttrace/ui/app.py`) runs under `AppTest` of Streamlit. Its client sends every request to the real backend app in the same process, so the page, the API, the question service, the tools, the answer check, and the library are the real code; only the chat model is scripted.

```bash
uv run pytest tests/ui --no-cov
```

| File | Covers | Tests |
| --- | --- | --- |
| `tests/ui/test_page_library.py` | Layout, the Report Library, the selection (PT-01 to PT-09, PT-59) | 23 |
| `tests/ui/test_page_assistant.py` | The assistant: questions, steps, answers, follow-ups, Clear (PT-10 to PT-25, PT-46, PT-47) | 32 |
| `tests/ui/test_page_evidence.py` | Citations and the Evidence Card (PT-26 to PT-40) | 34 |
| `tests/ui/test_page_viewer.py` | The Document Viewer (PT-41 to PT-45, PT-55 to PT-57) | 16 |
| `tests/ui/test_page_states.py` | Error states and the rules for text (PT-48 to PT-54, PT-58) | 33 |

- **Result of 2026-12-16**: 138 passed, 0 failed, 69 seconds.
- **Limits**: `AppTest` has no browser. It does not load the frame of the viewer, does not show the layout or time, and cannot click while a script runs.

## Level 2: Offline Run in a Browser (done once by the AI, not by a person)

During Code Generation, the AI started `uv run reporttrace` on the local library and drove the page in headless Microsoft Edge on Windows at 1440x900, 1920x1080, and 1366x768. A scratch harness (not in the repository) ran the real backend with the scripted model, so that citations could be clicked without a paid call. Seen there: the three areas, the selection, the viewer controls (Previous, Next, Back, find, enlarge), Single-Year and Comparison, the four parts of an answer, sentence, quote, and filed-figure citations moving and marking the frame, Clear, a failed question, and requests to `127.0.0.1` only. Five faults found this way were fixed (see the Code Summary of U4, Section 6).

This was the AI looking at a headless browser. It does not replace the checks by a person below.

## Level 3: Manual Checks by a Person (MV-1 to MV-8; not done)

Start ReportTrace with `uv run reporttrace` and open `http://127.0.0.1:8501`. None of these checks has been done by a person yet.

| Check | What to do and see | Needs a paid call |
| --- | --- | --- |
| MV-1 | Layout at 1440x900 and 1920x1080; each area scrolls by hand; the library collapses | No |
| MV-2 | Click a citation: the frame loads, jumps to the passage, the mark is visible; a second click jumps again | Yes, for a real answer |
| MV-3 | The steps appear one by one while the input is locked | Yes |
| MV-4 | Chrome and Edge on Windows, Safari and Chrome on macOS | No, for the layout |
| MV-5 | Close the tab during a question: the backend logs it as cancelled and accepts the next one | Yes (at most 12 requests) |
| MV-6 | One command starts both processes on `127.0.0.1`; Ctrl+C stops both, on Windows and on macOS | No |
| MV-7 | The Evidence Card marks, the copy control of the source line, and the sec.gov link opening in a new tab | Yes, for a real answer |
| MV-8 | The browser's network view shows only `127.0.0.1`, apart from a clicked sec.gov link | No |

The short real-model check of the page (one single-year question, one comparison, one question the reports cannot answer) needs at most 36 model requests and the budget approval of Xihe Xu. Record each check with the name of the person, the date, the browser, and what was seen.

## The Evaluation Run

The end-to-end metrics of the project (quote and figure accuracy, retrieval, honest gaps, answer quality, speed) come from `reporttrace-eval` on the team question set, with two raters per answer. The question set does not exist yet, and the run needs a paid call; see `performance-test-instructions.md`. The tool never writes questions, ratings, or checkers itself.
