"""Shared fixtures. Tests never read the real .env file and never use the network."""

from __future__ import annotations

from pathlib import Path

import pytest

from reporttrace.settings import Settings

TEST_KEY = "sk-test-not-a-real-key-123456"


def make_settings(tmp_path: Path, **overrides: object) -> Settings:
    """Return settings for tests, without reading the environment or .env."""
    values: dict[str, object] = {
        "openai_api_key": TEST_KEY,
        "openai_base_url": "https://api.example.test",
        "sec_user_agent": "ReportTrace tests test@example.test",
        "data_dir": tmp_path / "data",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path)
