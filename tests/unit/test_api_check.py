import json
from pathlib import Path

from langchain_core.embeddings import Embeddings
from langchain_core.messages import AIMessage

from reporttrace import api_check
from reporttrace.settings import Settings
from tests.conftest import TEST_KEY
from tests.fakes.embeddings import make_fake_embeddings
from tests.fakes.fake_model import scripted_model


class FailingEmbeddings(Embeddings):
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        raise RuntimeError(f"rejected key {TEST_KEY}")

    def embed_query(self, text: str) -> list[float]:
        raise RuntimeError("rejected")


def _tool_call_reply() -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": "add", "args": {"a": 2, "b": 3}, "id": "1"}])


def test_embedding_attempts_stop_at_the_first_pass_and_key_is_redacted(
    settings: Settings, tmp_path: Path
) -> None:
    model = scripted_model([_tool_call_reply()])
    attempts: list[tuple[str, Embeddings, list[str]]] = [
        ("1a api", FailingEmbeddings(), ["EMBEDDING_BACKEND=api"]),
        ("1b api no ctx", make_fake_embeddings(), ["EMBEDDING_CHECK_CTX_LENGTH=false"]),
        ("1c local", make_fake_embeddings(), ["EMBEDDING_BACKEND=local"]),
    ]
    records = api_check.run_checks(settings, chat_model=model, embedding_attempts=attempts)
    names = [r.name for r in records]
    assert names[:2] == ["1a api", "1b api no ctx"]
    assert "1c local" not in names
    assert records[0].error is not None and TEST_KEY not in records[0].error
    assert records[2].passed  # tool calling

    output = tmp_path / "logs" / "api_check.json"
    text = api_check.report(records, settings, output)
    assert "EMBEDDING_CHECK_CTX_LENGTH=false" in text
    assert TEST_KEY not in text
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert TEST_KEY not in output.read_text(encoding="utf-8")
    assert saved["passed"] is False  # check 3 fails: the fake gives no structured response


def test_all_passed_needs_one_embedding_and_both_model_checks() -> None:
    def record(name: str, passed: bool) -> api_check.CheckRecord:
        return api_check.CheckRecord(name, passed, 0.0, None, [])

    assert api_check.all_passed(
        [record("1a", False), record("1b", True), record("2", True), record("3", True)]
    )
    assert not api_check.all_passed([record("1a", False), record("2", True), record("3", True)])
    assert not api_check.all_passed([record("1a", True), record("2", True), record("3", False)])


def test_add_tool_adds() -> None:
    assert api_check.add.invoke({"a": 2, "b": 3}) == 5
