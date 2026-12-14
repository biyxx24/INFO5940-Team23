from pathlib import Path

import pytest

from reporttrace.settings import Settings, SettingsError, get_settings, load_settings
from tests.conftest import TEST_KEY, make_settings


def test_defaults_match_the_course_gateway(settings: Settings) -> None:
    assert settings.llm_model == "openai.gpt-4o"
    assert settings.embedding_model == "openai.text-embedding-3-large"
    assert settings.embedding_backend == "api"
    assert settings.embedding_check_ctx_length is True
    assert settings.backend_host == "127.0.0.1"


def test_key_never_appears_in_repr_or_str(settings: Settings) -> None:
    assert TEST_KEY not in repr(settings)
    assert TEST_KEY not in str(settings)
    assert settings.openai_api_key.get_secret_value() == TEST_KEY


def test_paths_are_under_the_data_folder(settings: Settings) -> None:
    assert settings.library_path == settings.data_dir / "reporttrace.db"
    assert settings.chroma_dir == settings.data_dir / "chroma"
    assert settings.raw_dir == settings.data_dir / "raw"
    assert settings.logs_dir == settings.data_dir / "logs"


def test_backend_host_must_be_local(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        make_settings(tmp_path, backend_host="0.0.0.0")


def test_missing_variables_are_named(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    for name in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "SEC_USER_AGENT"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(SettingsError) as error:
        load_settings()
    message = str(error.value)
    assert "OPENAI_API_KEY is missing" in message
    assert "SEC_USER_AGENT is missing" in message
    assert ".env.example" in message


def test_environment_wins_over_env_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text(
        "OPENAI_API_KEY=from-file\nOPENAI_BASE_URL=https://file.test\n"
        "SEC_USER_AGENT=file agent\nLLM_MODEL=file-model\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("LLM_MODEL", "env-model")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    settings = load_settings()
    assert settings.llm_model == "env-model"
    assert settings.openai_base_url == "https://file.test"


def test_get_settings_is_cached(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://x.test")
    monkeypatch.setenv("SEC_USER_AGENT", "agent")
    get_settings.cache_clear()
    try:
        assert get_settings() is get_settings()
    finally:
        get_settings.cache_clear()
