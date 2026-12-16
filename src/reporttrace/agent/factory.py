"""Builds the one agent of ReportTrace (C9, U3).

There is no custom graph, no second agent, and no retrieval outside the tools (BR-U3-1).
The service builds a new agent for each attempt; all agents share the checkpointer of the
service, so the thread of a conversation goes on across attempts and questions (BR-U3-3).
"""

from __future__ import annotations

import threading

from langchain.agents import create_agent
from langchain.agents.middleware.types import AgentState, InputAgentState, OutputAgentState
from langchain.agents.structured_output import ProviderStrategy
from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import StreamMode

from reporttrace.agent.answer_schema import AgentAnswer
from reporttrace.agent.context import AgentContext
from reporttrace.agent.middleware import PromptRenderer, ToolGateState, build_middleware
from reporttrace.tools import ALL_TOOLS

RECURSION_LIMIT = 100
STREAM_MODES: list[StreamMode] = ["updates", "custom"]

Agent = CompiledStateGraph[
    AgentState[AgentAnswer], AgentContext, InputAgentState, OutputAgentState[AgentAnswer]
]


def new_checkpointer() -> InMemorySaver:
    """The checkpointer of the service: threads in memory only (BR-U3-42).

    LangGraph stores the structured answer with the state of a thread, so the answer schema
    is named to the serializer; otherwise every read of a thread logs a warning.
    """
    serializer = JsonPlusSerializer(
        allowed_msgpack_modules=[(AgentAnswer.__module__, AgentAnswer.__name__)]
    )
    return InMemorySaver(serde=serializer)


def build_agent(
    model: BaseChatModel,
    checkpointer: InMemorySaver,
    *,
    run_limit: int,
    system_prompt: str,
    tool_lock: threading.Lock,
    gate_state: ToolGateState,
    prompt: PromptRenderer | None = None,
) -> Agent:
    """Build the agent of one attempt.

    ``run_limit`` is the number of tool calls the attempt may make (BR-U3-7), and
    ``system_prompt`` is the fixed prompt followed by the facts of the question (BR-U3-19).
    With ``prompt`` the system prompt is rendered again before every model request, for
    the calls that are left at that moment (BR-U3-99).
    The answer is bound with the strict schema, in tests as in production (BR-U3-2).
    """
    return create_agent(
        model=model,
        tools=ALL_TOOLS,
        system_prompt=system_prompt,
        middleware=build_middleware(run_limit, tool_lock, gate_state, prompt),
        context_schema=AgentContext,
        checkpointer=checkpointer,
        response_format=ProviderStrategy(AgentAnswer, strict=True),
    )


def run_config(thread_id: str) -> RunnableConfig:
    """The config of every run of an attempt (BR-U3-5): the thread of the conversation, one
    tool at a time, and a guard against a model that never answers."""
    return {
        "configurable": {"thread_id": thread_id},
        "max_concurrency": 1,
        "recursion_limit": RECURSION_LIMIT,
    }
