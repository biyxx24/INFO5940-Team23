"""``POST /api/questions`` and ``DELETE /api/conversations/{conversation_id}``.

The stream carries the events of the one question service of U3 and nothing invented: one
JSON object on each line, a line for each step when it happens, and exactly one final line,
``answer`` or ``error`` (BR-U4-20 to BR-U4-27). The answer line holds the checked answer as
U3 gives it, and the sources that U4 reads from the library (BR-U4-3, BR-U4-24).
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Path, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from reporttrace.api.dependencies import (
    Questions,
    RuntimeDep,
    require_library,
    require_questions,
)
from reporttrace.api.errors import (
    ERRORS,
    INTERNAL_ERROR,
    TICKER_NOT_FOUND,
    YEAR_NOT_AVAILABLE,
    ApiError,
)
from reporttrace.api.schemas import (
    CONVERSATION_ID_PATTERN,
    AnswerSources,
    AskRequest,
    ErrorEventSchema,
    StepSchema,
    answer_event_schema,
    error_event_schema,
    step_event_schema,
)
from reporttrace.api.sources import build_sources, empty_sources
from reporttrace.domain import AnswerEvent, ErrorEvent, QuestionRequest, Selection, StepEvent

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["questions"])

STREAM_MEDIA_TYPE = "application/x-ndjson"
STREAM_HEADERS = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}


def _line(event: BaseModel) -> str:
    """One event as one line of JSON, ended by a line feed (BR-U4-20)."""
    return event.model_dump_json() + "\n"


def _sources(event: AnswerEvent, questions: Questions) -> AnswerSources:
    """The sources of the answer. A failure never withholds the checked answer (BR-U4-25)."""
    try:
        return build_sources(
            event.answer,
            event.conversation_id,
            passages=questions.library.passages,
            figures=questions.library.figures,
            registry=questions.registry,
        )
    except Exception as error:
        logger.warning("the sources could not be built: %s", type(error).__name__)
        return empty_sources()


def question_lines(questions: Questions, request: QuestionRequest) -> Iterator[str]:
    """The lines of one question. Closing this iterator closes the iterator of ``ask``,
    which cancels the question in U3 and frees the conversation (BR-U4-27)."""
    events = questions.service.ask(request)
    steps: list[StepSchema] = []
    conversation_id: str | None = None
    final_sent = False
    try:
        for event in events:
            if final_sent:
                break
            if isinstance(event, StepEvent):
                step_line = step_event_schema(event)
                conversation_id = event.conversation_id
                steps.append(step_line.step)
                yield _line(step_line)
            elif isinstance(event, AnswerEvent):
                answer_line = answer_event_schema(event, _sources(event, questions))
                final_sent = True
                yield _line(answer_line)
            elif isinstance(event, ErrorEvent):
                error_line = error_event_schema(event)
                final_sent = True
                yield _line(error_line)
    except Exception as error:
        # A failure of the API code. Only its type is logged (BR-U4-19).
        logger.error("the stream of a question failed: %s", type(error).__name__)
        if not final_sent:
            yield _line(
                ErrorEventSchema(
                    conversation_id=conversation_id,
                    code=INTERNAL_ERROR,
                    message=ERRORS[INTERNAL_ERROR][1],
                    steps=steps,
                )
            )
    finally:
        close = getattr(events, "close", None)
        if callable(close):
            close()


@router.post("/questions")
def ask_question(body: AskRequest, request: Request, runtime: RuntimeDep) -> StreamingResponse:
    """Answer one question as a stream of lines.

    A request is refused before the stream starts: 422 for a field, 503 while the library
    is not ready, 404 for a company or a year that the library does not hold (BR-U4-15,
    BR-U4-11, BR-U4-16). The model is not called for a refused request.
    """
    questions = require_questions(runtime, require_library(request, runtime))
    companies = questions.library.companies
    if companies.get_company(body.ticker) is None:
        raise ApiError(TICKER_NOT_FOUND)
    available = {year.fiscal_year for year in companies.list_fiscal_years(body.ticker)}
    if any(year not in available for year in body.fiscal_years):
        raise ApiError(YEAR_NOT_AVAILABLE)
    selection = Selection(body.ticker, tuple(body.fiscal_years))
    question = QuestionRequest(body.question, selection, body.conversation_id)
    return StreamingResponse(
        question_lines(questions, question),
        media_type=STREAM_MEDIA_TYPE,
        headers=STREAM_HEADERS,
    )


@router.delete("/conversations/{conversation_id}", status_code=204)
def clear_conversation(
    conversation_id: Annotated[str, Path(pattern=CONVERSATION_ID_PATTERN)], runtime: RuntimeDep
) -> Response:
    """Clear one conversation. An unknown ID does nothing, also in the reduced state
    (BR-U4-30)."""
    if runtime.service is not None:
        runtime.service.clear(conversation_id)
    return Response(status_code=204)
