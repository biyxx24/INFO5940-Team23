# Business Rules: U0 Project foundation

Each rule has an ID so that tests and later documents can refer to it.

## 1. Settings

| ID | Rule | Source |
| --- | --- | --- |
| BR-U0-1 | Settings are read from environment variables and from a `.env` file in the current folder. An environment variable wins over the `.env` file. Unknown variables are ignored | `tech-env.md`, NFR-3.2 |
| BR-U0-2 | `OPENAI_API_KEY`, `OPENAI_BASE_URL`, and `SEC_USER_AGENT` are required. If one is missing, `get_settings()` raises an error that names the missing variable and says to copy `.env.example` to `.env` | NFR-3.2 |
| BR-U0-3 | The key is held as `SecretStr`. Its value never appears in `repr`, `str`, log messages, printed output, or error messages | NFR-3.2 |
| BR-U0-4 | `get_settings()` returns the same object on every call in one process (cached), so the `.env` file is read once | |
| BR-U0-5 | `backend_host` must be `127.0.0.1` or `localhost`. Any other value, for example `0.0.0.0`, is rejected with an error | NFR-3.1 |
| BR-U0-6 | `.env.example` lists every variable of Section 6 of `domain-entities.md`. Values: the Cornell base URL `https://api.ai.it.cornell.edu` (Question 2, A), the model defaults, `api`, `true`, and empty values for the key and the SEC contact string | Question 2, NFR-3.2 |

## 2. Models (`agent/models.py`)

| ID | Rule | Source |
| --- | --- | --- |
| BR-U0-7 | `agent/models.py` is the only module that imports `langchain_openai`. A test scans the source files and fails if another module does | NFR-6.3 |
| BR-U0-8 | The chat model is `ChatOpenAI` with `model=llm_model`, `base_url=openai_base_url`, `api_key=openai_api_key`, `temperature=0`, `timeout=60`, and `max_retries=2` | NFR-1.2 |
| BR-U0-9 | With `embedding_backend="api"`, the embeddings are `OpenAIEmbeddings` with `model=embedding_model`, the same base URL and key, and `check_embedding_ctx_length=embedding_check_ctx_length` | NFR-7.3 |
| BR-U0-10 | With `embedding_backend="local"`, the embeddings are Chroma's built-in model (all-MiniLM-L6-v2, run on the laptop), wrapped as a LangChain `Embeddings` object. No API call is made | NFR-7.3 |
| BR-U0-11 | `embedding_model_name(settings)` returns the name that identifies the embedding model: `embedding_model` for the API, or `chroma-default:all-MiniLM-L6-v2` for the local model. U1 records this name with the index (D10, NFR-7.4) | D10 |
| BR-U0-12 | Building a model makes no network call. A call happens only when the model is used | NFR-6.9 |
| BR-U0-13 | Importing `agent/models.py` switches LangSmith tracing off for the process: it sets `LANGSMITH_TRACING` and `LANGCHAIN_TRACING_V2` to `false` | NFR-4.2 |

## 3. The Cornell API Check

| ID | Rule | Source |
| --- | --- | --- |
| BR-U0-14 | The check is started by hand with `uv run python -m reporttrace.api_check`. It is not part of `uv run pytest` | Question 5, NFR-6.9 |
| BR-U0-15 | The check runs three checks in order: (1) embeddings, (2) GPT-4o tool calling, (3) `create_agent` with `response_format` and one tool | `unit-of-work.md` U0 |
| BR-U0-16 | Embeddings are tried in the order of NFR-7.3, stopping at the first attempt that passes: (a) the API with the configured settings; (b) the API with `check_embedding_ctx_length=False`; (c) Chroma's built-in model. An attempt passes when two short texts return two vectors of the same length, greater than zero | Question 6, NFR-7.3 |
| BR-U0-17 | Check 2 passes when the model, bound to one small tool, answers a prompt that needs that tool with at least one tool call naming it | NFR-7.2 |
| BR-U0-18 | Check 3 passes when an agent from `create_agent` with one tool and a Pydantic `response_format` returns a `structured_response` of that type | `application-design.md` Section 8 |
| BR-U0-19 | For each attempt, the check prints the check name, "passed" or "failed", the time taken, and for a failure the error type and message. It never prints the key. Before printing, any text equal to the key is replaced by `***` | NFR-3.2 |
| BR-U0-20 | At the end, the check prints the `.env` lines that match the first embedding attempt that passed (for example `EMBEDDING_CHECK_CTX_LENGTH=false`), and saves the same results as JSON to `data/logs/api_check.json` | Question 6 |
| BR-U0-21 | Exit code 0 when one embedding attempt, check 2, and check 3 pass; otherwise 1. A failure is decided by the team through the workflow before U1 continues (Q6) | `unit-of-work.md` U0 |
| BR-U0-22 | Each check uses at most a few short requests, so that the course quota is not used up | NFR-2 |

## 4. Project Setup and Test Fakes

| ID | Rule | Source |
| --- | --- | --- |
| BR-U0-23 | `.gitignore` ignores at least `.env`, `data/`, `.venv/`, and the tool caches | NFR-3.2, FR-10.2 |
| BR-U0-24 | `pyproject.toml` declares Python `>=3.12,<3.13`, the libraries of `tech-env.md`, the three entry points, ruff with line length 100, mypy that requires type hints on every function, and pytest with pytest-cov. The entry points of U1 and U4 point at modules that those units create | NFR-6.1, NFR-6.6 |
| BR-U0-25 | `FakeToolCallingModel` is a subclass of `GenericFakeChatModel` whose `bind_tools` returns the model itself. It returns its scripted messages in order | `tech-env.md` |
| BR-U0-26 | `make_fake_embeddings(size=32)` returns a `DeterministicFakeEmbedding`: the same text always gets the same vector | `tech-env.md` |
| BR-U0-27 | The sample 10-K page is invented text for ticker `AAPL`, fiscal year 2025, and says so in an HTML comment. It has the structure of a real 10-K: a table of contents; Items 1, 1A, 7, and 8; two notes inside Item 8 ("Note 1" and "Note 2"); and text outside any item (Question 7, A) | Question 7 |
| BR-U0-28 | The sample financial data file uses the SEC `companyfacts` JSON format. It holds a few line items (revenue, net income, total assets) for FY2024 and FY2025, each reported in the FY2025 10-K and some also in the FY2024 10-K, so that U1 and U2 can test values filed more than once (FR-6.3) | Question 7, FR-6.3 |
| BR-U0-29 | The `httpx.MockTransport` helper answers from a table that maps a URL to a response body. Any other URL gets status 404. It records every request so that tests can check the `User-Agent` header and the number of requests | NFR-6.9, FR-1.3 |
