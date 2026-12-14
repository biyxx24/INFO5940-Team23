# Business Logic Model: U0 Project foundation

U0 has little business logic of its own. It has three flows: loading the settings, building the models, and the Cornell API check. The rules referred to below are in `business-rules.md`.

## 1. Loading the Settings

```text
get_settings()
  |
  +-- cached object exists? --yes--> return it                       (BR-U0-4)
  |
  +-- read environment variables, then .env (environment wins)     (BR-U0-1)
  +-- required variable missing? --yes--> error naming it           (BR-U0-2)
  +-- backend_host not 127.0.0.1 / localhost? --yes--> error        (BR-U0-5)
  +-- return Settings (key held as SecretStr)                       (BR-U0-3)
```

Every entry point calls `get_settings()` once and passes the settings, or objects built from them, to the code that needs them. Library code does not call `get_settings()` itself, so tests can pass their own `Settings`.

## 2. Building the Models

```text
build_chat_model(settings)  -> ChatOpenAI(temperature=0, timeout=60, max_retries=2)   (BR-U0-8)

build_embeddings(settings)
  |
  +-- embedding_backend == "api"   -> OpenAIEmbeddings(check_embedding_ctx_length=setting)  (BR-U0-9)
  +-- embedding_backend == "local" -> ChromaDefaultEmbeddings (adapter, runs on the laptop)  (BR-U0-10)

embedding_model_name(settings) -> the name U1 records with the index                    (BR-U0-11)
```

The local adapter implements LangChain's `Embeddings` interface (`embed_documents`, `embed_query`) by calling Chroma's `DefaultEmbeddingFunction`. It loads the model on first use, not when it is built (BR-U0-12). On first use Chroma downloads the small model once to the user's cache folder.

**Who uses what.** U1 calls `build_embeddings` and `embedding_model_name` in the ingestion script. U3 calls `build_chat_model`. U4 calls both when the backend starts. No other module creates a model (BR-U0-7).

## 3. The Cornell API Check

```text
uv run python -m reporttrace.api_check
  |
  +-- load settings; print which variables are set (never the key)
  |
  +-- Check 1, embeddings (stop at the first pass)                  (BR-U0-16)
  |     (a) API, configured settings
  |     (b) API, check_embedding_ctx_length=False
  |     (c) Chroma built-in model on the laptop
  |
  +-- Check 2, tool calling: bind one tool, ask, expect a tool call (BR-U0-17)
  |
  +-- Check 3, create_agent + response_format + one tool            (BR-U0-18)
  |
  +-- print a results table and the .env lines to use               (BR-U0-19, BR-U0-20)
  +-- save data/logs/api_check.json
  +-- exit 0 if (one of 1a/1b/1c) and 2 and 3 passed, else 1        (BR-U0-21)
```

Each check is a function that returns a result record (name, passed, seconds, error). A failure in one check does not stop the others, so one run shows the whole picture. Errors are caught per check, and the error text is cleaned of the key before it is stored (BR-U0-19).

**Check 2 in detail.** The tool is `add(a: int, b: int) -> int`. The prompt is "Use the add tool to add 2 and 3." The check passes if the reply has a tool call named `add`. The tool is not run.

**Check 3 in detail.** The agent has the tool `add`, and its response format is a Pydantic model `CheckAnswer(total: int, explanation: str)`. The input is "What is 2 + 3? Use the add tool." The check passes if `result["structured_response"]` is a `CheckAnswer`. It does not check the arithmetic: the aim is to confirm that the gateway supports the features, not to judge the model.

**After the check.** The team records the result in U0's code summary (`unit-of-work.md` U0). If check 2 or 3 fails, or all three embedding attempts fail, the team decides on a change through the workflow before U1 continues (Q6).

## 4. Test Fakes

| Fake | Used by | Behaviour |
| --- | --- | --- |
| `FakeToolCallingModel` | U3, U4 | Returns scripted `AIMessage`s in order, including tool calls; `bind_tools` returns the model itself (BR-U0-25) |
| `make_fake_embeddings()` | U1 to U4 | Deterministic vectors (BR-U0-26) |
| `sample_10k.html` and `sample_companyfacts.json` | U1 to U4 | The invented sample report and its financial data (BR-U0-27, BR-U0-28) |
| `sec_mock_transport(routes)` | U1 | An `httpx.MockTransport` that answers from a URL table and records requests (BR-U0-29) |

The fakes live in `tests/fakes/`. Paths to the sample files are given by helper functions (`sample_10k_path()`, `sample_companyfacts_path()`), so tests do not build paths by hand.

## 5. Traceability

| Requirement | Where it is met |
| --- | --- |
| NFR-1.2 | BR-U0-8 |
| NFR-3.2 | BR-U0-2, BR-U0-3, BR-U0-6, BR-U0-19, BR-U0-23 |
| NFR-3.8, NFR-6.1 | BR-U0-24 (`uv.lock` committed) |
| NFR-4.2 (no tracing) | BR-U0-13 |
| NFR-6.3 | BR-U0-7 |
| NFR-6.6, NFR-6.10 | BR-U0-24 |
| NFR-6.9 | BR-U0-12, BR-U0-14, BR-U0-25 to BR-U0-29 |
| NFR-7.2 | BR-U0-17 |
| NFR-7.3 | BR-U0-9, BR-U0-10, BR-U0-16 |
| NFR-7.5 | The base URL and model names are settings, so an Ollama server can be used by changing `.env` |
