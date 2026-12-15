from __future__ import annotations

from datetime import date
from decimal import Decimal

from reporttrace.agent.context import EvidenceRecord, id_kind
from reporttrace.domain import Calculation, Figure, Passage


def _passage(evidence_id: str = "AAPL-FY2025-ITEM7-0000", text: str = "First.") -> Passage:
    return Passage(evidence_id, "AAPL", 2025, "Item 7", 0, text, "u")


def _figure() -> Figure:
    return Figure(
        "AAPL-FIG-REV-FY2024-R2025",
        "AAPL",
        "revenue",
        "Net sales",
        2024,
        None,
        date(2024, 9, 28),
        Decimal(1),
        "USD",
        2025,
        "u",
    )


def test_id_kind_comes_from_the_pattern() -> None:
    assert id_kind("AAPL-FY2025-I8N12-0004") == "passage"
    assert id_kind("AAPL-FIG-REV-FY2024-R2025") == "figure"
    assert id_kind("CALC-007") == "calculation"
    assert id_kind("made-up") is None


def test_adding_an_item_twice_keeps_the_first_copy_and_the_order() -> None:
    record = EvidenceRecord()
    record.add_passages([_passage(), _passage("AAPL-FY2025-ITEM7-0001")])
    record.add_passages([_passage(text="Changed.")])
    assert [p.evidence_id for p in record.passages()] == [
        "AAPL-FY2025-ITEM7-0000",
        "AAPL-FY2025-ITEM7-0001",
    ]
    assert record.passage("AAPL-FY2025-ITEM7-0000") == _passage()


def test_calculation_ids_count_up_per_record() -> None:
    record = EvidenceRecord()
    assert [record.next_calculation_id() for _ in range(3)] == ["CALC-001", "CALC-002", "CALC-003"]
    assert EvidenceRecord().next_calculation_id() == "CALC-001"


def test_lookups_and_fiscal_years() -> None:
    record = EvidenceRecord()
    record.add_passages([_passage()])
    record.add_figures([_figure()])
    calc = Calculation("CALC-001", "sum", [Decimal(1)], ["x"], Decimal(1), "f", fiscal_year=None)
    record.add_calculation(calc)
    assert record.contains("AAPL-FY2025-ITEM7-0000")
    assert record.contains("AAPL-FIG-REV-FY2024-R2025")
    assert record.contains("CALC-001")
    assert not record.contains("CALC-002")
    assert record.fiscal_year_of("AAPL-FY2025-ITEM7-0000") == 2025
    assert record.fiscal_year_of("AAPL-FIG-REV-FY2024-R2025") == 2024
    assert record.fiscal_year_of("CALC-001") is None
    assert record.fiscal_year_of("unknown") is None
    assert record.figure("AAPL-FIG-REV-FY2024-R2025") == _figure()
    assert record.figures() == [_figure()]
    assert record.calculation("CALC-001") == calc
    assert record.calculations() == [calc]
