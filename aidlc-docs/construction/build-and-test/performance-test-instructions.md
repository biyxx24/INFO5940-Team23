# Performance Test Instructions

## Purpose

ReportTrace is a local application for one person on a laptop (127.0.0.1 only). There is no load or stress target: the requirements set no number of users or requests per second. The only performance requirement is the speed of an answer.

## Performance Requirements

| Requirement | Target | Status |
| --- | --- | --- |
| Speed (Section 7 of `requirements.md`, NFR-1.1) | Median time to answer at most 30 seconds for one year and 60 seconds for a comparison | **Not measured.** It needs the real chat model (a paid call) and the team question set |
| NFR-1.2 | Each model call has a 60-second timeout, 2 retries, and `temperature=0` | Checked by unit tests of the model settings (U3) |
| NFR-1.3 | No overall time limit for one question; at most 10 tool calls per question | Checked by unit and integration tests of the agent loop (U3) |

The speed target is a goal, not an acceptance criterion (Q23). The final evaluation run reports the real number, and a missed target is explained there.

## How the Speed Target Is Measured (paid; not run)

The question set `evaluation/questions.json` does not exist yet: the team writes it by hand (at least 30 questions, each with its author and checker). After that, the member who holds the budget runs:

```bash
uv run reporttrace-eval check
uv run reporttrace-eval run
uv run reporttrace-eval run --confirm-real-model --max-model-calls N
uv run reporttrace-eval report evaluation/<run folder>
```

- `check` validates the question set and calls no model.
- `run` without the flag prints how many questions it would send and the highest number of model requests, and stops before any model is built.
- With `--confirm-real-model`, every model request and every retry counts against `N` (default: questions x 12); a request beyond it is refused before it is sent.
- `report` computes the metrics, including the median time of single-year and comparison questions, from the run log.

| Paid check | Model requests at most |
| --- | --- |
| Evaluation run with 30 questions | 360 (30 x 12) |
| Short real-model check of the page (one single-year, one comparison, one unanswerable question) | 36 |
| Closing the browser tab during a real question (MV-5) | 12 |

None of these was run: the stage was carried out without a paid API call, at the instruction of Xihe Xu.

## Offline Measurement of 2026-12-16 (no model time)

To see that the parts of ReportTrace around the model are not slow, the backend was built by `build_runtime` on a copy of `data/live-check` (3 companies, 7 reports) with the local embedding model. The recording model stood for the chat model, so the time of the model itself is **not** in these numbers. The script was a one-off and is not in the repository.

| Measurement | Median | Max | Runs |
| --- | --- | --- | --- |
| Build of the runtime at start | 132.7 ms | | 1 |
| `GET /api/health` | 2.9 ms | 16.6 ms | 20 |
| `GET /api/companies` | 3.3 ms | 7.4 ms | 20 |
| Report details, first request | 6.2 ms | 8.3 ms | 7 |
| Report details, second request | 3.2 ms | 3.9 ms | 7 |
| Document page of a report (largest 424,523 bytes) | 4.6 ms | 76.1 ms | 7 |
| Search in one report | 5.0 ms | 6.6 ms | 7 |
| Location of a filed figure in its report | 8.1 ms each | | 60 figures |
| One question with the real tools, the real answer check, and the run log (scripted model) | 197.5 ms | 271.9 ms | 5 |
| Page under `AppTest`: first run | 717.8 ms | | 1 |
| Page: tick a report | 28.8 ms | | 1 |
| Page: ask a question (all runs) | 188.3 ms | | 1 |
| Page: open a citation | 31.0 ms | | 1 |

The page raised no exception. Two earlier runs gave similar numbers.

### Reading the numbers

- Outside the model, a question takes about 0.2 seconds, so the speed target depends on the model: its number of requests (at most 12 for one question) and the time of each.
- These numbers come from one laptop (Windows 11) and are not a benchmark.

## Optimization

Nothing is to be optimized before the real median is known. If the evaluation run misses the target, the run log (`RunRecord`) holds the total time of each question, the time of each step, and the numbers of model calls and tool calls, which tell where the time went.
