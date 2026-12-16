"""The one place that builds what the backend and the evaluation share (U4, DC-2).

``build_runtime`` opens the report library read-only and builds the stores of U1, the two
models, the passage index, and the one ``QuestionService`` of U3. A problem of the library
does not raise: it is reported as a problem code, so that the backend can start and the page
can explain what is wrong (BR-U4-10). While it checks, nothing is created on disk.
"""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from typing import TYPE_CHECKING

from reporttrace.agent.conversations import ConversationRegistry
from reporttrace.agent.factory import new_checkpointer
from reporttrace.agent.models import build_chat_model, build_embeddings, embedding_model_name
from reporttrace.agent.run_log import RunLogWriter
from reporttrace.agent.service import QuestionService
from reporttrace.settings import Settings
from reporttrace.storage.companies import CompanyStore
from reporttrace.storage.database import open_library
from reporttrace.storage.figures import FigureStore
from reporttrace.storage.library_info import BUILT_AT_KEY, LibraryInfoStore
from reporttrace.storage.passages import PassageStore
from reporttrace.storage.vectors import PassageIndex

if TYPE_CHECKING:
    # Only the names of two types for the signatures: U4 uses no part of LangChain itself.
    from langchain_core.embeddings import Embeddings
    from langchain_core.language_models import BaseChatModel

logger = logging.getLogger(__name__)

LIBRARY_MISSING = "LIBRARY_MISSING"
LIBRARY_EMPTY = "LIBRARY_EMPTY"
INDEX_MISSING = "INDEX_MISSING"
EMBEDDING_MODEL_MISMATCH = "EMBEDDING_MODEL_MISMATCH"


@dataclass(frozen=True)
class RuntimeProblem:
    """One reason why the product cannot work in full, with the way to recover.

    The texts are fixed. They name commands and variables, never a value of a setting and
    never a path of the laptop (BR-U4-18).
    """

    code: str
    message: str
    recovery: str


PROBLEMS = {
    LIBRARY_MISSING: RuntimeProblem(
        LIBRARY_MISSING,
        "The report library was not found.",
        "Build it with `uv run reporttrace-ingest --tickers <TICKERS> --years 3`, or set "
        "`DATA_DIR` to the folder that holds the library, then start ReportTrace again.",
    ),
    LIBRARY_EMPTY: RuntimeProblem(
        LIBRARY_EMPTY,
        "The report library holds no report.",
        "Run `uv run reporttrace-ingest` for at least one company, then start ReportTrace again.",
    ),
    INDEX_MISSING: RuntimeProblem(
        INDEX_MISSING,
        "The search index of the library was not found or is empty.",
        "Run `uv run reporttrace-ingest` again; it builds the index.",
    ),
    EMBEDDING_MODEL_MISMATCH: RuntimeProblem(
        EMBEDDING_MODEL_MISMATCH,
        "The search index was built with another embedding model than the one in the settings.",
        "Set `EMBEDDING_BACKEND` and `EMBEDDING_MODEL` to the model that built the library, or "
        "build the library again.",
    ),
}


@dataclass
class Runtime:
    """What every request shares. The stores are ``None`` only when the library is missing;
    the registry and the service are ``None`` while questions are not accepted."""

    settings: Settings
    companies: CompanyStore | None = None
    passages: PassageStore | None = None
    figures: FigureStore | None = None
    library_info: LibraryInfoStore | None = None
    registry: ConversationRegistry | None = None
    service: QuestionService | None = None
    problems: tuple[RuntimeProblem, ...] = ()
    connection: sqlite3.Connection | None = None

    @property
    def library_ready(self) -> bool:
        """True when the reading endpoints can work: the library file could be opened."""
        return self.companies is not None

    @property
    def questions_ready(self) -> bool:
        """True when there is no problem at all and the one service exists."""
        return not self.problems and self.service is not None

    @property
    def configured_embedding_model(self) -> str:
        """The name of the embedding model that the settings select. It is not a secret."""
        return embedding_model_name(self.settings)

    @property
    def library_built_at(self) -> str | None:
        """The date the library was built, as the library stores it."""
        return self.library_info.get(BUILT_AT_KEY) if self.library_info is not None else None

    def close(self) -> None:
        """Close the connection of the library. Safe to call more than once."""
        if self.connection is not None:
            self.connection.close()
            self.connection = None


def _open(settings: Settings) -> sqlite3.Connection | None:
    """Open the library read-only, or return ``None`` when it is not a library."""
    try:
        connection = open_library(settings.library_path, read_only=True)
    except (OSError, sqlite3.Error) as error:
        logger.warning("the report library could not be opened: %s", type(error).__name__)
        return None
    try:
        CompanyStore(connection).list_companies()
        LibraryInfoStore(connection).embedding_model()
    except sqlite3.Error as error:
        logger.warning("the report library could not be read: %s", type(error).__name__)
        connection.close()
        return None
    return connection


def _index(settings: Settings, embeddings: Embeddings | None) -> PassageIndex | None:
    """Open the index when its folder exists and it holds a passage; otherwise ``None``."""
    try:
        index = PassageIndex(settings.chroma_dir, embeddings or build_embeddings(settings))
        return index if index.count() > 0 else None
    except Exception as error:
        logger.warning("the search index could not be opened: %s", type(error).__name__)
        return None


def build_runtime(
    settings: Settings,
    *,
    chat_model: BaseChatModel | None = None,
    embeddings: Embeddings | None = None,
) -> Runtime:
    """Build the runtime of the process (BR-U4-9).

    The two keyword arguments exist for tests and offline checks, which pass a scripted
    model and fake embeddings. Production passes none: the models come from
    ``agent/models.py``, the only module that builds them (NFR-6.3).
    """
    connection = _open(settings)
    if connection is None:
        return Runtime(settings, problems=(PROBLEMS[LIBRARY_MISSING],))
    companies = CompanyStore(connection)
    passages = PassageStore(connection)
    figures = FigureStore(connection)
    info = LibraryInfoStore(connection)
    runtime = Runtime(
        settings,
        companies=companies,
        passages=passages,
        figures=figures,
        library_info=info,
        connection=connection,
    )

    def degraded(code: str) -> Runtime:
        runtime.problems = (PROBLEMS[code],)
        return runtime

    if not companies.list_companies():
        return degraded(LIBRARY_EMPTY)
    # The folder is checked first, because opening an index creates its folder.
    if not settings.chroma_dir.is_dir():
        return degraded(INDEX_MISSING)
    if not info.matches_embedding_model(embedding_model_name(settings)):
        # An index is never searched with another model than the one that built it.
        return degraded(EMBEDDING_MODEL_MISMATCH)
    index = _index(settings, embeddings)
    if index is None:
        return degraded(INDEX_MISSING)

    model = chat_model or build_chat_model(settings)
    checkpointer = new_checkpointer()
    registry = ConversationRegistry(checkpointer)
    run_log = RunLogWriter(
        settings.logs_dir,
        secrets=[
            settings.openai_api_key.get_secret_value(),
            settings.openai_base_url,
            settings.sec_user_agent,
        ],
    )
    runtime.registry = registry
    runtime.service = QuestionService(
        model,
        index,
        passages,
        figures,
        companies,
        registry,
        run_log,
        checkpointer,
        model_name=settings.llm_model,
    )
    return runtime
