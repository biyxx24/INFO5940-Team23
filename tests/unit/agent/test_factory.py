"""The agent as it is built for one attempt (UT-F1)."""

from __future__ import annotations

from reporttrace.agent.answer_schema import AgentAnswer
from reporttrace.agent.factory import RECURSION_LIMIT, STREAM_MODES, run_config
from tests.fakes.answers import make_answer
from tests.fakes.library import SampleLibrary
from tests.fakes.question_service import run_attempt
from tests.fakes.recording_model import answer_message, tool_calls

REV25 = "AAPL-FIG-REV-FY2025-R2025"


def test_run_config_and_stream_modes() -> None:
    assert run_config("thread-9") == {
        "configurable": {"thread_id": "thread-9"},
        "max_concurrency": 1,
        "recursion_limit": 100,
    }
    assert RECURSION_LIMIT == 100 and STREAM_MODES == ["updates", "custom"]


def test_the_agent_has_the_tools_the_strict_schema_and_the_middleware(
    library: SampleLibrary,
) -> None:
    answer = make_answer(not_found=[])
    run = run_attempt(
        library,
        [
            tool_calls(("find_financial_data", {"line_item": "revenue", "fiscal_year": 2025})),
            answer_message(answer),
        ],
        system_prompt="The prompt of this attempt.",
    )

    # the four tools and the strict answer schema are bound for every model call
    assert len(run.model.calls) == 2
    for call in run.model.calls:
        assert call.tools == ["search_report", "read_section", "find_financial_data", "calculate"]
        assert (call.strict, call.schema_name) == (True, "AgentAnswer")
    # the system prompt is sent first and is not stored in the thread
    assert run.model.calls[0].messages[0].content == "The prompt of this attempt."
    assert [message.type for message in run.messages()] == ["human", "ai", "tool", "ai"]

    # the tool ran through the gate with the context of the run
    assert run.event_trace()[0][0] == "tool_started" and run.state.counted == 1
    assert run.context.evidence.contains(REV25)

    # the answer comes as the structured response of the last model update
    assert isinstance(run.answer(), AgentAnswer) and run.answer() == answer
    # the limit of LangChain counts the call of this run
    assert run.updates("ToolCallLimitMiddleware.after_model") == [
        {"thread_tool_call_count": {"__all__": 1}, "run_tool_call_count": {"__all__": 1}}
    ]
