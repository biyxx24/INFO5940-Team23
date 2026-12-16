"""What an endpoint needs from the runtime (BR-U4-11).

``require_library`` and ``require_questions`` answer ``LIBRARY_NOT_READY`` with the first
problem of the start and its way to recover, so the page can always explain what is wrong.
An endpoint calls them itself, as its first step: the fields of a request are then checked
before the state of the library, and a request that is not valid is always answered with
``VALIDATION_ERROR`` (BR-U4-15).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request

from reporttrace.agent.conversations import ConversationRegistry
from reporttrace.agent.service import QuestionService
from reporttrace.api.errors import INTERNAL_ERROR, ApiError, library_not_ready
from reporttrace.api.reports import ReportCache
from reporttrace.runtime import Runtime
from reporttrace.settings import Settings
from reporttrace.storage.companies import CompanyStore
from reporttrace.storage.figures import FigureStore
from reporttrace.storage.library_info import LibraryInfoStore
from reporttrace.storage.passages import PassageStore


@dataclass(frozen=True)
class Library:
    """The stores of a library that can be read, and the cache of its composed reports."""

    settings: Settings
    companies: CompanyStore
    passages: PassageStore
    figures: FigureStore
    info: LibraryInfoStore
    reports: ReportCache


@dataclass(frozen=True)
class Questions:
    """The one question service with its registry, and the library it answers from."""

    service: QuestionService
    registry: ConversationRegistry
    library: Library


def get_runtime(request: Request) -> Runtime:
    """The runtime that ``create_app`` built once for the process (BR-U4-9)."""
    runtime = request.app.state.runtime
    if not isinstance(runtime, Runtime):
        raise ApiError(INTERNAL_ERROR)
    return runtime


def _not_ready(runtime: Runtime) -> ApiError:
    first = runtime.problems[0] if runtime.problems else None
    if first is None:
        return ApiError(INTERNAL_ERROR)
    return library_not_ready(first.message, first.recovery)


def require_library(request: Request, runtime: Runtime) -> Library:
    """The library, or ``LIBRARY_NOT_READY`` when its file could not be opened."""
    if (
        runtime.companies is None
        or runtime.passages is None
        or runtime.figures is None
        or runtime.library_info is None
    ):
        raise _not_ready(runtime)
    reports = request.app.state.reports
    if not isinstance(reports, ReportCache):
        raise ApiError(INTERNAL_ERROR)
    return Library(
        settings=runtime.settings,
        companies=runtime.companies,
        passages=runtime.passages,
        figures=runtime.figures,
        info=runtime.library_info,
        reports=reports,
    )


def require_questions(runtime: Runtime, library: Library) -> Questions:
    """The question service, or ``LIBRARY_NOT_READY`` while any problem is open."""
    if runtime.problems or runtime.service is None or runtime.registry is None:
        raise _not_ready(runtime)
    return Questions(service=runtime.service, registry=runtime.registry, library=library)


RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
