"""Conversations in memory (C8, U3).

A conversation belongs to one selection. It holds the ID of its thread in the checkpointer
and its own evidence record. Nothing is stored: a restart loses every conversation
(BR-U3-42). There is no size bound and no eviction (BR-U3-45).
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4

from langgraph.checkpoint.memory import InMemorySaver

from reporttrace.agent.context import EvidenceRecord
from reporttrace.domain import Selection

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass
class Conversation:
    """One conversation: a selection, a thread, and the evidence found so far."""

    conversation_id: str
    thread_id: str
    selection: Selection
    evidence: EvidenceRecord = field(default_factory=EvidenceRecord)
    started_at: datetime = field(default_factory=_now)
    last_used_at: datetime = field(default_factory=_now)
    questions: int = 0
    active_run_id: str | None = None
    closed: bool = False
    tool_lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)


class ConversationBusy(Exception):
    """Another run holds the conversation (BR-U3-46)."""

    def __init__(self, conversation_id: str) -> None:
        super().__init__("the conversation is answering another question")
        self.conversation_id = conversation_id


class ConversationRegistry:
    """Finds, opens, holds, and deletes conversations. Every method runs under one lock."""

    def __init__(self, checkpointer: InMemorySaver) -> None:
        self._checkpointer = checkpointer
        self._lock = threading.Lock()
        self._conversations: dict[str, Conversation] = {}

    def resolve(self, conversation_id: str | None, selection: Selection) -> Conversation:
        """Return the conversation of a question (BR-U3-40).

        A known ID with the same selection continues its conversation. With no ID, an
        unknown ID, or another selection, a new conversation starts; a conversation left by
        a change of selection is closed at once.
        """
        with self._lock:
            return self._resolve(conversation_id, selection)

    def start_question(
        self, conversation_id: str | None, selection: Selection, run_id: str
    ) -> Conversation:
        """Resolve the conversation and make the run its holder, in one step.

        Raises ``ConversationBusy`` when another run holds it; nothing is changed then.
        Setting the holder is the last action, so an exception leaves nothing held.
        """
        with self._lock:
            conversation = self._resolve(conversation_id, selection)
            if conversation.active_run_id is not None:
                raise ConversationBusy(conversation.conversation_id)
            conversation.active_run_id = run_id
            return conversation

    def finish_question(self, conversation: Conversation, run_id: str) -> None:
        """Release the conversation, but only for its holder (BR-U3-84). A closed
        conversation is deleted now."""
        with self._lock:
            if conversation.active_run_id != run_id:
                logger.warning("a run that does not hold a conversation tried to release it")
                return
            conversation.active_run_id = None
            conversation.last_used_at = _now()
            if conversation.closed:
                self._delete(conversation)

    def close(self, conversation: Conversation) -> None:
        """Close a conversation: its ID is unknown from now on (BR-U3-78, BR-U3-79). It is
        deleted at once when it is idle, and otherwise when its holder releases it."""
        with self._lock:
            self._close(conversation)

    def get(self, conversation_id: str) -> Conversation | None:
        """Return a conversation by its ID, or ``None``; a closed one is unknown."""
        with self._lock:
            return self._conversations.get(conversation_id)

    def clear(self, conversation_id: str) -> None:
        """Delete a conversation, its thread, and its evidence (BR-U3-44). An unknown ID
        does nothing."""
        with self._lock:
            conversation = self._conversations.get(conversation_id)
            if conversation is not None:
                self._close(conversation)

    # --- under the lock ----------------------------------------------------------------------

    def _resolve(self, conversation_id: str | None, selection: Selection) -> Conversation:
        known = self._conversations.get(conversation_id) if conversation_id else None
        if known is not None:
            if known.selection == selection:
                return known
            self._close(known)
        conversation = Conversation(
            conversation_id=uuid4().hex, thread_id=uuid4().hex, selection=selection
        )
        self._conversations[conversation.conversation_id] = conversation
        return conversation

    def _close(self, conversation: Conversation) -> None:
        conversation.closed = True
        if self._conversations.get(conversation.conversation_id) is conversation:
            del self._conversations[conversation.conversation_id]
        if conversation.active_run_id is None:
            self._delete(conversation)

    def _delete(self, conversation: Conversation) -> None:
        """Drop the thread and the evidence. The registry entry is gone in any case, so
        the ID can never be resolved again."""
        if self._conversations.get(conversation.conversation_id) is conversation:
            del self._conversations[conversation.conversation_id]
        conversation.evidence = EvidenceRecord()
        try:
            self._checkpointer.delete_thread(conversation.thread_id)
        except Exception as error:
            logger.warning(
                "the thread of a deleted conversation could not be removed: %s",
                type(error).__name__,
            )
