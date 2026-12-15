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

    Items are kept by ID in the order they were first added. Adding an item again keeps its
    place and stores the copy just read, so a text or value that changed in the library does
    not stay in the evidence (BR-U2-56); the change is recorded as an anomaly. U3 keeps one
    record per conversation and replaces it when the selection changes.

    The record also keeps what the tools found out about the library: anomalies (an item was
    dropped or corrected), faults (the library cannot serve a request; U3 reports an error),
    the labels of the line items, and, for each figure, the different values that other
    selected reports filed for the same line item and year.
    """

    _passages: dict[str, Passage] = field(default_factory=dict)
    _figures: dict[str, Figure] = field(default_factory=dict)
    _calculations: dict[str, Calculation] = field(default_factory=dict)
    _calculation_count: int = 0
    _anomalies: list[str] = field(default_factory=list)
    _faults: list[str] = field(default_factory=list)
    _line_item_labels: dict[str, str] = field(default_factory=dict)
    _differences: dict[str, list[Figure]] = field(default_factory=dict)

    def add_passages(self, passages: list[Passage]) -> None:
        """Add passages that a tool returned; a passage read again replaces its older copy."""
        for passage in passages:
            known = self._passages.get(passage.evidence_id)
            if known is not None and known.text != passage.text:
                self.add_anomaly(
                    f"{passage.evidence_id}: the text changed during the conversation; "
                    "the text read last is used"
                )
            self._passages[passage.evidence_id] = passage

    def add_figures(self, figures: list[Figure]) -> None:
        """Add figures that a tool returned; a figure read again replaces its older copy."""
        for figure in figures:
            known = self._figures.get(figure.figure_id)
            if known is not None and known.value != figure.value:
                self.add_anomaly(
                    f"{figure.figure_id}: the value changed during the conversation; "
                    "the value read last is used"
                )
            self._figures[figure.figure_id] = figure

    def add_calculation(self, calculation: Calculation) -> None:
        """Add one result of ``calculate``."""
        self._calculations[calculation.calculation_id] = calculation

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

    # What a calculation is made of ------------------------------------------------------

    def source_figures(self, item_id: str) -> list[Figure]:
        """Return the filed figures behind an item: itself, or the inputs of a calculation.

        Inputs that are calculations are followed down to their figures. Quoted figures are
        passages and are not returned.
        """
        figure = self._figures.get(item_id)
        if figure is not None:
            return [figure]
        found: dict[str, Figure] = {}
        self._collect(item_id, found, set())
        return list(found.values())

    def _collect(self, item_id: str, found: dict[str, Figure], seen: set[str]) -> None:
        calculation = self._calculations.get(item_id)
        if calculation is None or item_id in seen:
            return
        seen.add(item_id)
        for source in calculation.operand_sources:
            figure = self._figures.get(source)
            if figure is not None:
                found[figure.figure_id] = figure
            else:
                self._collect(source, found, seen)

    def fiscal_years_of(self, item_id: str) -> set[int]:
        """Return every fiscal year an item is about: one for a figure, more for a calculation.

        A passage gives no year here, because a report also writes about earlier years.
        """
        return {figure.fiscal_year for figure in self.source_figures(item_id)}

    # What the tools learned about the library --------------------------------------------

    def add_anomaly(self, message: str) -> None:
        """Record that an item was dropped or corrected (for the run log)."""
        if message not in self._anomalies:
            self._anomalies.append(message)

    def anomalies(self) -> list[str]:
        """Return the anomalies, in the order they were recorded."""
        return list(self._anomalies)

    def add_fault(self, message: str) -> None:
        """Record that the library could not serve a request (U3 reports an error)."""
        if message not in self._faults:
            self._faults.append(message)

    def faults(self) -> list[str]:
        """Return the library faults, in the order they were recorded."""
        return list(self._faults)

    def set_line_item_labels(self, labels: dict[str, str]) -> None:
        """Remember the display label of each line item, for figure rows and formulas."""
        self._line_item_labels.update(labels)

    def line_item_label(self, line_item: str) -> str:
        """Return the display label of a line item; the key itself when it is not known."""
        return self._line_item_labels.get(line_item, line_item)

    def line_item_labels(self) -> dict[str, str]:
        """Return the display labels that the tools have seen."""
        return dict(self._line_item_labels)

    def set_differences(self, figure_id: str, others: list[Figure]) -> None:
        """Record the different values that other selected reports filed for a figure."""
        self._differences[figure_id] = list(others)

    def differences(self, figure_id: str) -> list[Figure]:
        """Return the different values of other selected reports for a figure (BR-U2-58)."""
        return list(self._differences.get(figure_id, []))


@dataclass
class AgentContext:
    """The runtime context of one agent call; the model never sees it (FR-2.4)."""

    selection: Selection
    index: PassageIndex
    passages: PassageStore
    figures: FigureStore
    evidence: EvidenceRecord
