import json

import httpx
from langchain_core.messages import AIMessage

from tests.fakes.embeddings import make_fake_embeddings
from tests.fakes.fake_model import scripted_model
from tests.fakes.http import sec_mock_transport
from tests.fakes.sample_report import (
    sample_10k_path,
    sample_companyfacts_path,
    sample_submissions_path,
)


def test_fake_model_returns_scripted_messages_and_binds_tools() -> None:
    call = {"name": "add", "args": {"a": 2, "b": 3}, "id": "call-1"}
    model = scripted_model([AIMessage(content="", tool_calls=[call]), AIMessage(content="5")])
    bound = model.bind_tools([])
    assert bound is model
    first = model.invoke("hi")
    assert isinstance(first, AIMessage) and first.tool_calls[0]["name"] == "add"
    assert model.invoke("again").content == "5"


def test_fake_embeddings_are_deterministic() -> None:
    embeddings = make_fake_embeddings()
    assert embeddings.embed_query("x") == embeddings.embed_query("x")
    assert len(embeddings.embed_query("x")) == 32


def test_sec_mock_answers_from_the_table_and_records_requests() -> None:
    mock = sec_mock_transport({"https://www.sec.gov/a.json": {"ok": True}})
    with mock.client() as client:
        ok = client.get("https://www.sec.gov/a.json", headers={"User-Agent": "tests"})
        missing = client.get("https://www.sec.gov/b.json")
    assert ok.json() == {"ok": True}
    assert missing.status_code == httpx.codes.NOT_FOUND
    assert mock.requests[0].headers["User-Agent"] == "tests"
    assert len(mock.requests) == 2


def test_sample_files_say_they_are_invented() -> None:
    for year in (2024, 2025):
        assert "INVENTED SAMPLE" in sample_10k_path(year).read_text(encoding="utf-8")
    facts = json.loads(sample_companyfacts_path().read_text(encoding="utf-8"))
    assert "INVENTED" in facts["_comment"]
    assert json.loads(sample_submissions_path().read_text(encoding="utf-8"))["tickers"] == ["AAPL"]


def test_recording_model_follows_its_script_and_records_each_call() -> None:
    """UT-R1."""
    import pytest

    from tests.fakes.answers import make_answer
    from tests.fakes.recording_model import (
        answer_message,
        recording_model,
        text_message,
        tool_calls,
    )

    first = tool_calls(("search_report", {"query": "net sales", "fiscal_year": 2025}))
    model = recording_model(
        [
            first,
            RuntimeError("service down"),
            lambda: text_message("held"),
            answer_message(make_answer()),
        ]
    )
    schema = {"type": "json_schema", "json_schema": {"name": "AgentAnswer", "strict": True}}
    assert (
        model.bind_tools([{"function": {"name": "search_report"}}], response_format=schema) is model
    )

    assert model.invoke("one").tool_calls[0]["name"] == "search_report"
    with pytest.raises(RuntimeError, match="service down"):
        model.invoke("two")
    assert model.invoke("three").content == "held"
    model.bind_tools([], response_format=schema)
    assert json.loads(model.invoke("four").content)["scope"] == "answered"

    assert [call.tools for call in model.calls] == [["search_report"]] * 3 + [[]]
    assert all(call.strict is True and call.schema_name == "AgentAnswer" for call in model.calls)
    assert model.calls[0].messages[0].content == "one"
    with pytest.raises(AssertionError, match="model call 5 has none"):
        model.invoke("five")
    assert model.overrun
