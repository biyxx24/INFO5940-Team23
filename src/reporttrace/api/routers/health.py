"""``GET /api/health``: the state of the backend and of the library (BR-U4-12)."""

from __future__ import annotations

from fastapi import APIRouter

from reporttrace.api.dependencies import RuntimeDep
from reporttrace.api.schemas import HealthResponse, ProblemSchema

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse)
def get_health(runtime: RuntimeDep) -> HealthResponse:
    """Always answers 200. It reads counts from the library and makes no model call and
    no search of the index."""
    companies = runtime.companies.list_companies() if runtime.companies is not None else []
    reports = (
        sum(len(runtime.companies.list_fiscal_years(company.ticker)) for company in companies)
        if runtime.companies is not None
        else 0
    )
    info = runtime.library_info
    configured = runtime.configured_embedding_model
    return HealthResponse(
        status="degraded" if runtime.problems else "ok",
        library_loaded=runtime.library_ready,
        index_ready=runtime.service is not None,
        embedding_model_matches=info is not None and info.matches_embedding_model(configured),
        questions_enabled=runtime.questions_ready,
        companies=len(companies),
        reports=reports,
        library_built_at=runtime.library_built_at,
        library_embedding_model=info.embedding_model() if info is not None else None,
        configured_embedding_model=configured,
        problems=[
            ProblemSchema.model_validate(
                {"code": problem.code, "message": problem.message, "recovery": problem.recovery}
            )
            for problem in runtime.problems
        ],
    )
