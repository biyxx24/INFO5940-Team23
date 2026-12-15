"""The Cornell API check: ``uv run python -m reporttrace.api_check``.

It checks the three API features that later units depend on (BR-U0-15):
1. embeddings, with the fallbacks of NFR-7.3;
2. GPT-4o tool calling;
3. ``create_agent`` with ``response_format`` and one tool.

It never prints the key (BR-U0-19) and is not part of ``uv run pytest`` (BR-U0-14).
"""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from functools import partial
from pathlib import Path

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from pydantic import BaseModel

from reporttrace.agent.models import (
    ChromaDefaultEmbeddings,
    build_api_embeddings,
    build_chat_model,
)
from reporttrace.settings import Settings, SettingsError, load_settings

EMBEDDING_TEXTS = ["Revenue grew in fiscal 2025.", "Risk factors include competition."]


@dataclass(frozen=True)
class CheckRecord:
    """The result of one check attempt."""

    name: str
    passed: bool
    seconds: float
    error: str | None
    env_lines: list[str]


class CheckAnswer(BaseModel):
    """The response format used in check 3."""

    total: int
    explanation: str


@tool
def add(a: int, b: int) -> int:
    """Add two whole numbers."""
    return a + b


def redact(text: str, secret: str) -> str:
    """Replace every occurrence of the secret by ``***`` (BR-U0-19)."""
    if secret:
        text = text.replace(secret, "***")
    return text


def run_attempt(
    name: str, action: Callable[[], None], secret: str, env_lines: list[str] | None = None
) -> CheckRecord:
    """Run one attempt; a failure is caught and recorded, never raised."""
    start = time.perf_counter()
    try:
        action()
    except Exception as error:  # noqa: BLE001 - every failure must be reported, not raised
        message = redact(f"{type(error).__name__}: {error}", secret)
        return CheckRecord(name, False, round(time.perf_counter() - start, 2), message, [])
    return CheckRecord(name, True, round(time.perf_counter() - start, 2), None, env_lines or [])


def check_embeddings(embeddings: Embeddings) -> None:
    """Pass when two texts give two vectors of the same, non-zero length (BR-U0-16)."""
    vectors = embeddings.embed_documents(EMBEDDING_TEXTS)
    if len(vectors) != len(EMBEDDING_TEXTS):
        raise AssertionError(f"expected {len(EMBEDDING_TEXTS)} vectors, got {len(vectors)}")
    lengths = {len(vector) for vector in vectors}
    if len(lengths) != 1 or 0 in lengths:
        raise AssertionError(f"unexpected vector lengths {sorted(lengths)}")


def check_tool_calling(model: BaseChatModel) -> None:
    """Pass when the model answers with a tool call naming ``add`` (BR-U0-17)."""
    reply = model.bind_tools([add]).invoke("Use the add tool to add 2 and 3.")
    if not isinstance(reply, AIMessage) or not any(c["name"] == "add" for c in reply.tool_calls):
        raise AssertionError("the reply has no tool call named 'add'")


def check_structured_agent(model: BaseChatModel) -> None:
    """Pass when ``create_agent`` returns a ``CheckAnswer`` (BR-U0-18)."""
    from langchain.agents import create_agent

    agent = create_agent(model=model, tools=[add], response_format=CheckAnswer)
    result = agent.invoke({"messages": [{"role": "user", "content": "What is 2 + 3? Use add."}]})
    if not isinstance(result.get("structured_response"), CheckAnswer):
        raise AssertionError("no structured_response of type CheckAnswer")


def run_checks(
    settings: Settings,
    *,
    chat_model: BaseChatModel | None = None,
    embedding_attempts: list[tuple[str, Embeddings, list[str]]] | None = None,
) -> list[CheckRecord]:
    """Run the three checks; embeddings stop at the first attempt that passes."""
    secret = settings.openai_api_key.get_secret_value()
    if embedding_attempts is None:
        embedding_attempts = [
            (
                "1a embeddings, API, configured settings",
                build_api_embeddings(
                    settings, check_ctx_length=settings.embedding_check_ctx_length
                ),
                [
                    "EMBEDDING_BACKEND=api",
                    f"EMBEDDING_CHECK_CTX_LENGTH={str(settings.embedding_check_ctx_length).lower()}",
                ],
            ),
            (
                "1b embeddings, API, check_embedding_ctx_length=False",
                build_api_embeddings(settings, check_ctx_length=False),
                ["EMBEDDING_BACKEND=api", "EMBEDDING_CHECK_CTX_LENGTH=false"],
            ),
            (
                "1c embeddings, Chroma built-in model on this laptop",
                ChromaDefaultEmbeddings(),
                ["EMBEDDING_BACKEND=local"],
            ),
        ]
    records: list[CheckRecord] = []
    for name, embeddings, env_lines in embedding_attempts:
        record = run_attempt(name, partial(check_embeddings, embeddings), secret, env_lines)
        records.append(record)
        if record.passed:
            break
    model = chat_model if chat_model is not None else build_chat_model(settings)
    records.append(run_attempt("2 tool calling", partial(check_tool_calling, model), secret))
    records.append(
        run_attempt(
            "3 create_agent + response_format", partial(check_structured_agent, model), secret
        )
    )
    return records


def all_passed(records: list[CheckRecord]) -> bool:
    """True when one embedding attempt, check 2, and check 3 passed (BR-U0-21)."""
    embedding_ok = any(r.passed for r in records if r.name.startswith("1"))
    others = [r for r in records if not r.name.startswith("1")]
    return embedding_ok and len(others) == 2 and all(r.passed for r in others)


def report(records: list[CheckRecord], settings: Settings, output: Path) -> str:
    """Return the printed report and save the results as JSON (BR-U0-20)."""
    lines = [
        f"LLM_MODEL={settings.llm_model}",
        f"EMBEDDING_MODEL={settings.embedding_model}",
        f"OPENAI_BASE_URL={settings.openai_base_url}",
        "OPENAI_API_KEY=(set, not shown)",
        "",
    ]
    for record in records:
        status = "passed" if record.passed else "failed"
        lines.append(f"[{status}] {record.name} ({record.seconds:.2f} s)")
        if record.error:
            lines.append(f"    {record.error}")
    env_lines = next((r.env_lines for r in records if r.passed and r.env_lines), [])
    lines.append("")
    if env_lines:
        lines.append("Put these lines in .env:")
        lines.extend(f"    {line}" for line in env_lines)
    else:
        lines.append("No embedding attempt passed.")
    lines.append("RESULT: " + ("all checks passed" if all_passed(records) else "a check failed"))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(
            {"passed": all_passed(records), "checks": [asdict(r) for r in records]}, indent=2
        ),
        encoding="utf-8",
    )
    return "\n".join(lines)


def main() -> int:
    """Run the check and return the exit code."""
    try:
        settings = load_settings()
    except SettingsError as error:
        print(error, file=sys.stderr)
        return 1
    records = run_checks(settings)
    print(report(records, settings, settings.logs_dir / "api_check.json"))
    return 0 if all_passed(records) else 1


if __name__ == "__main__":
    raise SystemExit(main())
