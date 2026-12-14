"""Settings read from the environment and the ``.env`` file (C2)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ALLOWED_HOSTS = ("127.0.0.1", "localhost")


class SettingsError(RuntimeError):
    """Raised when the settings are missing or invalid. The message never holds the key."""


class Settings(BaseSettings):
    """All configuration of ReportTrace. The key is held as ``SecretStr`` (NFR-3.2)."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    openai_api_key: SecretStr
    openai_base_url: str
    llm_model: str = "openai.gpt-4o"
    embedding_model: str = "openai.text-embedding-3-large"
    embedding_backend: Literal["api", "local"] = "api"
    embedding_check_ctx_length: bool = True
    sec_user_agent: str
    data_dir: Path = Path("data")
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    page_port: int = 8501

    @field_validator("backend_host")
    @classmethod
    def _local_host_only(cls, value: str) -> str:
        if value not in ALLOWED_HOSTS:
            raise ValueError("BACKEND_HOST must be 127.0.0.1 or localhost (NFR-3.1).")
        return value

    @field_validator("openai_base_url", "sec_user_agent")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value.strip()

    @property
    def library_path(self) -> Path:
        """The SQLite file of the report library."""
        return self.data_dir / "reporttrace.db"

    @property
    def chroma_dir(self) -> Path:
        """The folder of the Chroma vector index."""
        return self.data_dir / "chroma"

    @property
    def raw_dir(self) -> Path:
        """The folder of the downloaded SEC files."""
        return self.data_dir / "raw"

    @property
    def logs_dir(self) -> Path:
        """The folder of the run logs."""
        return self.data_dir / "logs"


def load_settings(**overrides: object) -> Settings:
    """Read the settings; raise ``SettingsError`` that names every missing or bad variable."""
    try:
        return Settings(**overrides)  # type: ignore[arg-type]
    except ValidationError as error:
        problems = []
        for item in error.errors():
            name = str(item["loc"][0]).upper() if item["loc"] else "SETTINGS"
            if item["type"] == "missing":
                problems.append(f"{name} is missing")
            else:
                problems.append(f"{name}: {item['msg']}")
        raise SettingsError(
            "Invalid settings: "
            + "; ".join(problems)
            + ". Copy .env.example to .env and fill in the values."
        ) from None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the settings read from the environment and the .env file (cached)."""
    return load_settings()
