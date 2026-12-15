"""The evidence of a conversation and the runtime context of the agent (U2).

This is a leaf module: it imports only domain and storage types, so the tools may import it
without importing the rest of the agent (NFR-6.2).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from reporttrace.domain import (
    CALCULATION_ID_PATTERN,
    EVIDENCE_ID_PATTERN,
    FIGURE_ID_PATTERN,
    Calculation,
    Figure,
    Passage,
    Selection,
)
from reporttrace.storage.figures import FigureStore
from reporttrace.storage.passages import PassageStore
from reporttrace.storage.vectors import PassageIndex

_EVIDENCE_RE = re.compile(EVIDENCE_ID_PATTERN)
_FIGURE_RE = re.compile(FIGURE_ID_PATTERN)
_CALCULATION_RE = re.compile(CALCULATION_ID_PATTERN)


def id_kind(item_id: str) -> str | None:
    """Return ``passage``, ``figure``, or ``calculation`` from the pattern of an ID, or ``None``."""
    if _EVIDENCE_RE.match(item_id):
        return "passage"
    if _FIGURE_RE.match(item_id):
        return "figure"
    if _CALCULATION_RE.match(item_id):
        return "calculation"
    return None


@dataclass
class EvidenceRecord:
    """Everything the tools returned in the current conversation (FR-8.5).

    Items are kept by ID in the order they were first added; adding an item again keeps the
    first copy. U3 keeps one record per conversation and replaces it when the selection changes.
    """

    _passages: dict[str, Passage] = field(default_factory=dict)
    _figures: dict[str, Figure] = field(default_factory=dict)
    _calculations: dict[str, Calculation] = field(default_factory=dict)
    _calculation_count: int = 0

    def add_passages(self, passages: list[Passage]) -> None:
        """Add passages that a tool returned."""
        for passage in passages:
            self._passages.setdefault(passage.evidence_id, passage)

    def add_figures(self, figures: list[Figure]) -> None:
        """Add figures that a tool returned."""
        for figure in figures:
            self._figures.setdefault(figure.figure_id, figure)

    def add_calculation(self, calculation: Calculation) -> None:
        """Add one result of ``calculate``."""
        self._calculations.setdefault(calculation.calculation_id, calculation)

    def next_calculation_id(self) -> str:
        """Return the next calculation ID of this conversation: CALC-001, CALC-002, ..."""
        self._calculation_count += 1
        return f"CALC-{self._calculation_count:03d}"

    def passage(self, evidence_id: str) -> Passage | None:
        """Return a passage of the evidence, or ``None``."""
        return self._passages.get(evidence_id)

    def figure(self, figure_id: str) -> Figure | None:
        """Return a figure of the evidence, or ``None``."""
        return self._figures.get(figure_id)

    def calculation(self, calculation_id: str) -> Calculation | None:
        """Return a calculation of the evidence, or ``None``."""
        return self._calculations.get(calculation_id)

    def passages(self) -> list[Passage]:
        """Return every passage, in the order they were added."""
        return list(self._passages.values())

    def figures(self) -> list[Figure]:
        """Return every figure, in the order they were added."""
        return list(self._figures.values())

    def calculations(self) -> list[Calculation]:
        """Return every calculation, in the order they were added."""
        return list(self._calculations.values())

    def contains(self, item_id: str) -> bool:
        """True when the ID names a passage, figure, or calculation of the evidence."""
        return (
            item_id in self._passages or item_id in self._figures or item_id in self._calculations
        )

    def fiscal_year_of(self, item_id: str) -> int | None:
        """Return the fiscal year of an item, or ``None`` (unknown ID or a multi-year result)."""
        if item_id in self._passages:
            return self._passages[item_id].fiscal_year
        if item_id in self._figures:
            return self._figures[item_id].fiscal_year
        if item_id in self._calculations:
            return self._calculations[item_id].fiscal_year
        return None


@dataclass
class AgentContext:
    """The runtime context of one agent call; the model never sees it (FR-2.4)."""

    selection: Selection
    index: PassageIndex
    passages: PassageStore
    figures: FigureStore
    evidence: EvidenceRecord
