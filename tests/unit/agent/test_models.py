import os
from pathlib import Path

from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from reporttrace.agent import models
from reporttrace.settings import Settings
from tests.conftest import make_settings

SRC = Path(__file__).resolve().parents[3] / "src" / "reporttrace"


def test_chat_model_uses_the_fixed_call_settings(settings: Settings) -> None:
    model = models.build_chat_model(settings)
    assert isinstance(model, ChatOpenAI)
    assert model.model_name == "openai.gpt-4o"
    assert model.temperature == 0
    assert model.request_timeout == 60
    assert model.max_retries == 2


def test_api_embeddings_follow_the_settings(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, embedding_check_ctx_length=False)
    embeddings = models.build_embeddings(settings)
    assert isinstance(embeddings, OpenAIEmbeddings)
    assert embeddings.model == "openai.text-embedding-3-large"
    assert embeddings.check_embedding_ctx_length is False
    assert models.embedding_model_name(settings) == "openai.text-embedding-3-large"


def test_local_embeddings_are_built_without_loading_the_model(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, embedding_backend="local")
    embeddings = models.build_embeddings(settings)
    assert isinstance(embeddings, models.ChromaDefaultEmbeddings)
    assert embeddings._function is None
    assert models.embedding_model_name(settings) == "chroma-default:all-MiniLM-L6-v2"


def test_local_embeddings_convert_vectors_to_floats() -> None:
    embeddings = models.ChromaDefaultEmbeddings()
    embeddings._function = lambda texts: [[1, 2] for _ in texts]
    assert embeddings.embed_documents(["a", "b"]) == [[1.0, 2.0], [1.0, 2.0]]
    assert embeddings.embed_query("a") == [1.0, 2.0]


def test_tracing_is_switched_off() -> None:
    assert os.environ["LANGSMITH_TRACING"] == "false"
    assert os.environ["LANGCHAIN_TRACING_V2"] == "false"


def test_only_models_module_imports_langchain_openai() -> None:
    offenders = [
        path.relative_to(SRC).as_posix()
        for path in SRC.rglob("*.py")
        if "langchain_openai" in path.read_text(encoding="utf-8")
        and path.relative_to(SRC).as_posix() != "agent/models.py"
    ]
    assert offenders == []
