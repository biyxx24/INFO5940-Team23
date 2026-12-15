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
