from __future__ import annotations

from datetime import date
from decimal import Decimal

from reporttrace.agent.context import EvidenceRecord, id_kind
from reporttrace.domain import Calculation, Figure, Passage

D = Decimal


def _passage(evidence_id: str = "AAPL-FY2025-ITEM7-0000", text: str = "First.") -> Passage:
    return Passage(evidence_id, "AAPL", 2025, "Item 7", 0, text, "u")


def _figure(
    year: int = 2024, source: int = 2025, value: str = "1", item: str = "revenue"
) -> Figure:
    code = {"revenue": "REV", "net_income": "NETINC"}[item]
    return Figure(
        f"AAPL-FIG-{code}-FY{year}-R{source}",
        "AAPL",
        item,
        "Net sales",
        year,
        None,
        date(year, 9, 28),
        D(value),
        "USD",
        source,
        "u",
    )


def test_id_kind_comes_from_the_pattern() -> None:
    assert id_kind("AAPL-FY2025-I8N12-0004") == "passage"
    assert id_kind("AAPL-FIG-REV-FY2024-R2025") == "figure"
    assert id_kind("CALC-007") == "calculation"
    assert id_kind("made-up") is None


def test_adding_an_item_twice_keeps_the_latest_copy_and_the_order() -> None:
    # Changed by UC-3: the copy read last replaces the older one, so a text that changed in
    # the library does not stay in the evidence; the change is recorded.
    record = EvidenceRecord()
    record.add_passages([_passage(), _passage("AAPL-FY2025-ITEM7-0001")])
    record.add_passages([_passage(text="Changed.")])
    assert [p.evidence_id for p in record.passages()] == [
        "AAPL-FY2025-ITEM7-0000",
        "AAPL-FY2025-ITEM7-0001",
    ]
    assert record.passage("AAPL-FY2025-ITEM7-0000") == _passage(text="Changed.")
    assert record.anomalies() == [
        "AAPL-FY2025-ITEM7-0000: the text changed during the conversation; "
        "the text read last is used"
    ]


def test_adding_the_same_copy_again_records_nothing() -> None:
    record = EvidenceRecord()
    record.add_passages([_passage()])
    record.add_passages([_passage()])
    record.add_figures([_figure()])
    record.add_figures([_figure()])
    assert record.anomalies() == []
    record.add_figures([_figure(value="2")])
    assert record.figure("AAPL-FIG-REV-FY2024-R2025") == _figure(value="2")
    assert len(record.anomalies()) == 1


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


def test_the_figures_behind_a_calculation_are_followed_through_other_calculations() -> None:
    record = EvidenceRecord()
    old, new = _figure(2024, 2024, "10"), _figure(2025, 2025, "12")
    income = _figure(2025, 2025, "3", item="net_income")
    record.add_figures([old, new, income])
    record.add_passages([_passage()])
    growth = Calculation(
        "CALC-001", "percent_change", [D(10), D(12)], [old.figure_id, new.figure_id], D(20), "f"
    )
    margin = Calculation(
        "CALC-002", "percent_of", [D(3), D(12)], [income.figure_id, new.figure_id], D(25), "f"
    )
    mixed = Calculation(
        "CALC-003",
        "sum",
        [D(20), D(25), D(1)],
        ["CALC-001", "CALC-002", _passage().evidence_id],
        D(46),
        "f",
    )
    for calculation in (growth, margin, mixed):
        record.add_calculation(calculation)
    assert record.source_figures(old.figure_id) == [old]
    assert record.source_figures("CALC-001") == [old, new]
    assert record.source_figures("CALC-003") == [old, new, income]
    assert record.fiscal_years_of("CALC-001") == {2024, 2025}
    assert record.fiscal_years_of("CALC-002") == {2025}
    assert record.fiscal_years_of(_passage().evidence_id) == set()
    assert record.source_figures("CALC-404") == []


def test_what_the_tools_learned_is_kept_once_and_in_order() -> None:
    record = EvidenceRecord()
    record.add_anomaly("first")
    record.add_anomaly("second")
    record.add_anomaly("first")
    record.add_fault("index empty")
    record.add_fault("index empty")
    assert record.anomalies() == ["first", "second"]
    assert record.faults() == ["index empty"]
    record.set_line_item_labels({"revenue": "Revenue"})
    assert record.line_item_label("revenue") == "Revenue"
    assert record.line_item_label("net_income") == "net_income"
    assert record.line_item_labels() == {"revenue": "Revenue"}
    own, other = _figure(2024, 2024, "10"), _figure(2024, 2025, "11")
    record.set_differences(own.figure_id, [other])
    assert record.differences(own.figure_id) == [other]
    assert record.differences(other.figure_id) == []
