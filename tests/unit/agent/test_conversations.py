"""Conversations in memory (UT-C1 to UT-C11)."""

from __future__ import annotations

import logging

import pytest
from hypothesis import given
from hypothesis import strategies as st
from langgraph.checkpoint.memory import InMemorySaver

from reporttrace.agent.context import EvidenceRecord
from reporttrace.agent.conversations import Conversation, ConversationBusy, ConversationRegistry
from reporttrace.agent.factory import run_config
from reporttrace.domain import Selection
from tests.fakes.answers import make_answer
from tests.fakes.library import SampleLibrary
from tests.fakes.question_service import run_attempt
from tests.fakes.recording_model import answer_message, tool_calls
from tests.fakes.runtime import make_context

BOTH = Selection("AAPL", [2024, 2025])
ONE = Selection("AAPL", [2025])
OTHER = Selection("MSFT", [2024, 2025])
REV25 = "AAPL-FIG-REV-FY2025-R2025"


class Saver(InMemorySaver):
    """An in-memory checkpointer that records which threads were deleted."""

    def __init__(self) -> None:
        super().__init__()
        self.deleted: list[str] = []

    def delete_thread(self, thread_id: str) -> None:
        self.deleted.append(thread_id)
        super().delete_thread(thread_id)


@pytest.fixture
def saver() -> Saver:
    return Saver()


@pytest.fixture
def registry(saver: Saver) -> ConversationRegistry:
    return ConversationRegistry(saver)


def answer_in(conversation: Conversation, library: SampleLibrary, saver: Saver) -> None:
    """Write a real thread and real evidence for a conversation."""
    context = make_context(library, list(conversation.selection.fiscal_years))
    context.evidence = conversation.evidence
    run_attempt(
        library,
        [
            tool_calls(("find_financial_data", {"line_item": "revenue", "fiscal_year": 2025})),
            answer_message(make_answer()),
        ],
        context=context,
        checkpointer=saver,
        thread_id=conversation.thread_id,
    )


def has_thread(saver: Saver, conversation: Conversation) -> bool:
    return saver.get_tuple(run_config(conversation.thread_id)) is not None


# UT-C1 ---------------------------------------------------------------------------------


def test_new_conversation_for_no_id_or_an_unknown_id(registry: ConversationRegistry) -> None:
    first = registry.resolve(None, BOTH)
    second = registry.resolve("", BOTH)
    third = registry.resolve("0123456789abcdef0123456789abcdef", BOTH)

    ids = {first.conversation_id, second.conversation_id, third.conversation_id}
    threads = {first.thread_id, second.thread_id, third.thread_id}
    assert len(ids) == 3 and len(threads) == 3 and not ids & threads
    for conversation in (first, second, third):
        assert len(conversation.conversation_id) == 32 and len(conversation.thread_id) == 32
        assert conversation.conversation_id != conversation.thread_id
        assert conversation.selection == BOTH and conversation.questions == 0
        assert conversation.active_run_id is None and not conversation.closed
        assert conversation.evidence.passages() == [] and conversation.started_at.tzinfo
        assert registry.get(conversation.conversation_id) is conversation
    assert registry.get("unknown") is None


# UT-C2 ---------------------------------------------------------------------------------


def test_the_same_selection_continues_the_conversation(registry: ConversationRegistry) -> None:
    first = registry.resolve(None, BOTH)
    assert registry.resolve(first.conversation_id, Selection("AAPL", [2024, 2025])) is first
    assert registry.resolve(first.conversation_id, Selection("AAPL", [2025, 2024])) is first
    assert not first.closed


# UT-C3 and UT-C4 -----------------------------------------------------------------------


def test_another_selection_gives_a_new_conversation(
    registry: ConversationRegistry, saver: Saver, library: SampleLibrary
) -> None:
    first = registry.resolve(None, BOTH)
    answer_in(first, library, saver)
    assert has_thread(saver, first) and first.evidence.contains(REV25)

    second = registry.resolve(first.conversation_id, ONE)

    assert second is not first and second.conversation_id != first.conversation_id
    assert second.thread_id != first.thread_id and second.selection == ONE
    assert second.evidence is not first.evidence and not second.evidence.contains(REV25)
    # the old conversation is gone: its thread, its evidence, and its ID
    assert first.closed and not has_thread(saver, first) and saver.deleted == [first.thread_id]
    assert not first.evidence.contains(REV25)
    assert registry.get(first.conversation_id) is None


def test_changing_back_gives_a_new_conversation_again(registry: ConversationRegistry) -> None:
    first = registry.resolve(None, BOTH)
    second = registry.resolve(first.conversation_id, ONE)
    third = registry.resolve(second.conversation_id, BOTH)
    # also with the ID of the first conversation, which is unknown now
    fourth = registry.resolve(first.conversation_id, BOTH)

    conversations = [first, second, third, fourth]
    assert len({c.conversation_id for c in conversations}) == 4
    assert len({c.thread_id for c in conversations}) == 4
    assert first.closed and second.closed and not third.closed and not fourth.closed


def test_another_company_gives_a_new_conversation(registry: ConversationRegistry) -> None:
    first = registry.resolve(None, BOTH)
    second = registry.resolve(first.conversation_id, OTHER)
    assert second is not first and second.selection == OTHER and first.closed


# UT-C5 ---------------------------------------------------------------------------------


def test_clear_deletes_the_thread_and_the_evidence(
    registry: ConversationRegistry, saver: Saver, library: SampleLibrary
) -> None:
    conversation = registry.resolve(None, BOTH)
    other = registry.resolve(None, BOTH)
    answer_in(conversation, library, saver)
    answer_in(other, library, saver)

    registry.clear("unknown")
    registry.clear("")
    assert saver.deleted == [] and has_thread(saver, conversation)

    registry.clear(conversation.conversation_id)

    assert conversation.closed and registry.get(conversation.conversation_id) is None
    assert not has_thread(saver, conversation) and not conversation.evidence.contains(REV25)
    # the other conversation is untouched, and clearing twice does nothing more
    assert has_thread(saver, other) and other.evidence.contains(REV25)
    registry.clear(conversation.conversation_id)
    assert saver.deleted == [conversation.thread_id]
    # the next question with the old ID is answered on its own
    assert registry.resolve(conversation.conversation_id, BOTH) is not conversation


def test_a_thread_that_cannot_be_deleted_still_leaves_the_registry(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class Broken(InMemorySaver):
        def delete_thread(self, thread_id: str) -> None:
            raise RuntimeError("secret detail of the failure")

    registry = ConversationRegistry(Broken())
    conversation = registry.resolve(None, BOTH)
    with caplog.at_level(logging.WARNING):
        registry.clear(conversation.conversation_id)
    assert registry.get(conversation.conversation_id) is None and conversation.closed
    assert "RuntimeError" in caplog.text and "secret detail" not in caplog.text


# UT-C6 ---------------------------------------------------------------------------------


def test_a_second_question_for_an_answering_conversation_is_busy(
    registry: ConversationRegistry,
) -> None:
    conversation = registry.start_question(None, BOTH, "run-1")
    assert conversation.active_run_id == "run-1"

    with pytest.raises(ConversationBusy) as busy:
        registry.start_question(conversation.conversation_id, BOTH, "run-2")
    assert busy.value.conversation_id == conversation.conversation_id
    assert conversation.active_run_id == "run-1" and not conversation.closed
    assert registry.get(conversation.conversation_id) is conversation

    # other conversations are not affected
    other = registry.start_question(None, BOTH, "run-3")
    assert other is not conversation and other.active_run_id == "run-3"

    registry.finish_question(conversation, "run-1")
    assert registry.start_question(conversation.conversation_id, BOTH, "run-4") is conversation


# UT-C7 ---------------------------------------------------------------------------------


@pytest.mark.parametrize("how", ["clear", "selection"])
def test_a_conversation_closed_while_answering_is_deleted_at_release(
    how: str, registry: ConversationRegistry, saver: Saver, library: SampleLibrary
) -> None:
    conversation = registry.start_question(None, BOTH, "run-1")
    answer_in(conversation, library, saver)

    if how == "clear":
        registry.clear(conversation.conversation_id)
    else:
        registry.start_question(conversation.conversation_id, ONE, "run-2")

    # closed at once, but the thread and the evidence stay until the holder releases
    assert conversation.closed and conversation.active_run_id == "run-1"
    assert has_thread(saver, conversation) and conversation.evidence.contains(REV25)
    assert saver.deleted == []

    registry.finish_question(conversation, "run-1")

    assert conversation.active_run_id is None and saver.deleted == [conversation.thread_id]
    assert not has_thread(saver, conversation) and not conversation.evidence.contains(REV25)


# UT-C8 ---------------------------------------------------------------------------------


def test_25_conversations_share_nothing_and_none_is_evicted(saver: Saver) -> None:
    registry = ConversationRegistry(saver)
    tickers = ["AAPL", "MSFT", "NVDA", "WMT", "PFE"]
    year_sets = [[2021], [2022], [2023], [2021, 2022], [2022, 2023]]
    selections = [Selection(ticker, years) for ticker in tickers for years in year_sets]
    conversations = [registry.resolve(None, selection) for selection in selections]

    assert len(conversations) == 25
    assert len({c.conversation_id for c in conversations}) == 25
    assert len({c.thread_id for c in conversations}) == 25
    assert len({id(c.evidence) for c in conversations}) == 25
    assert len({id(c.tool_lock) for c in conversations}) == 25
    for conversation, selection in zip(conversations, selections, strict=True):
        assert registry.resolve(conversation.conversation_id, selection) is conversation
    assert saver.deleted == [] and not any(c.closed for c in conversations)

    # only clear and a change of selection delete a conversation
    registry.clear(conversations[0].conversation_id)
    registry.resolve(conversations[1].conversation_id, selections[0])
    assert saver.deleted == [conversations[0].thread_id, conversations[1].thread_id]
    assert all(registry.get(c.conversation_id) is c for c in conversations[2:])

    # a registry that is made again knows none of them
    again = ConversationRegistry(saver)
    assert all(again.get(c.conversation_id) is None for c in conversations)
    assert again.resolve(conversations[5].conversation_id, selections[5]) is not conversations[5]


# UT-C10 --------------------------------------------------------------------------------


def test_a_conversation_closed_while_answering_is_unknown_at_once(
    registry: ConversationRegistry,
) -> None:
    conversation = registry.start_question(None, BOTH, "run-1")
    conversation.evidence.add_anomaly("an old turn")
    registry.clear(conversation.conversation_id)

    # a question with the old ID is not busy and gets none of the old turns
    fresh = registry.start_question(conversation.conversation_id, BOTH, "run-2")
    assert fresh is not conversation and fresh.conversation_id != conversation.conversation_id
    assert fresh.thread_id != conversation.thread_id and fresh.active_run_id == "run-2"
    assert fresh.evidence.anomalies() == [] and registry.get(conversation.conversation_id) is None

    # the same when the conversation is left by a change of selection
    left = registry.start_question(fresh.conversation_id, ONE, "run-3")
    assert fresh.closed and left is not fresh
    again = registry.start_question(fresh.conversation_id, BOTH, "run-4")
    assert again is not fresh and again.active_run_id == "run-4"


# UT-C11 --------------------------------------------------------------------------------


def test_only_the_holder_releases(
    registry: ConversationRegistry, caplog: pytest.LogCaptureFixture
) -> None:
    conversation = registry.start_question(None, BOTH, "run-1")
    used = conversation.last_used_at

    with caplog.at_level(logging.WARNING):
        registry.finish_question(conversation, "run-2")
    assert conversation.active_run_id == "run-1" and conversation.last_used_at == used
    assert "does not hold" in caplog.text
    with pytest.raises(ConversationBusy):
        registry.start_question(conversation.conversation_id, BOTH, "run-2")

    registry.finish_question(conversation, "run-1")
    assert conversation.active_run_id is None and conversation.last_used_at >= used

    # a second call by the former holder changes nothing, also when another run holds now
    registry.start_question(conversation.conversation_id, BOTH, "run-3")
    registry.finish_question(conversation, "run-1")
    assert conversation.active_run_id == "run-3" and not conversation.closed


def test_close_is_what_the_service_uses_after_a_failed_roll_back(
    registry: ConversationRegistry, saver: Saver
) -> None:
    idle = registry.resolve(None, BOTH)
    registry.close(idle)
    assert idle.closed and saver.deleted == [idle.thread_id]

    held = registry.start_question(None, BOTH, "run-1")
    registry.close(held)
    assert held.closed and registry.get(held.conversation_id) is None
    assert saver.deleted == [idle.thread_id]
    registry.finish_question(held, "run-1")
    assert saver.deleted == [idle.thread_id, held.thread_id]
    assert isinstance(held.evidence, EvidenceRecord)


# UT-C9 ---------------------------------------------------------------------------------

_SELECTIONS = [
    Selection("AAPL", [2025]),
    Selection("AAPL", [2024, 2025]),
    Selection("AAPL", [2023, 2024, 2025]),
    Selection("MSFT", [2025]),
    Selection("MSFT", [2024, 2025]),
]
_STEP = st.tuples(
    st.sampled_from(_SELECTIONS),
    st.one_of(st.none(), st.just("unknown-id"), st.integers(0, 30)),
    st.sampled_from(["resolve", "resolve", "start", "clear"]),
)


@given(st.lists(_STEP, max_size=30))
def test_resolve_never_returns_another_selection(
    steps: list[tuple[Selection, str | int | None, str]],
) -> None:
    registry = ConversationRegistry(InMemorySaver())
    seen: list[Conversation] = []
    for number, (selection, source, action) in enumerate(steps):
        sent = (
            seen[source % len(seen)].conversation_id if isinstance(source, int) and seen else None
        )
        if isinstance(source, str):
            sent = source
        if action == "clear":
            registry.clear(sent or "")
            continue
        earlier = registry.get(sent) if sent else None
        if action == "start":
            try:
                found = registry.start_question(sent, selection, f"run-{number}")
            except ConversationBusy:
                assert earlier is not None and earlier.selection == selection
                continue
        else:
            found = registry.resolve(sent, selection)

        assert found.selection == selection and not found.closed
        if earlier is not None and earlier.selection == selection:
            assert found is earlier
        else:
            # a new conversation: nothing of an earlier one
            assert all(found is not old for old in seen)
            assert found.evidence.passages() == [] and found.questions == 0
            assert all(found.thread_id != old.thread_id for old in seen)
            if earlier is not None:
                assert earlier.closed and registry.get(earlier.conversation_id) is None
        seen.append(found)
