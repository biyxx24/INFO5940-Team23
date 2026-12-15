"""Figures that reports state on different bases: a stock split, a restatement, two concepts.

The data follows three real cases that the peer review of U2 named (change request UC-3):

* NVIDIA: diluted EPS of FY2024 is 11.93 in the FY2024 report and 1.19 in the FY2025 report,
  which adjusts it for the 10-for-1 stock split. FY2025 is 2.94. The comparable change is
  +147.06%; mixing the two reports gives -75.36%, which is wrong.
* Pfizer: revenue of FY2023 is 58,496 million in the FY2023 report and 59,553 million in the
  FY2024 report. FY2024 is 63,627 million. The comparable change is +6.84%, not +8.77%.
* Walmart: the value filed as revenue from contracts with customers (net sales, 674,538
  million) is not the total revenues of the income statement (680,985 million).

The approved rule for choosing a value (FR-6.3, D1) is unchanged. These tests show what the
tools and the check do under it, and what the rule proposed in RC-1 would give.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from reporttrace.agent.answer_schema import AgentAnswer, AgentSentence
from reporttrace.agent.checking import AnswerChecker
from reporttrace.agent.context import AgentContext, EvidenceRecord
from reporttrace.domain import Selection
from reporttrace.tools import calculate, find_financial_data
from reporttrace.tools.calculate import compute
from reporttrace.tools.errors import ToolError
from reporttrace.tools.find_financial_data import lookup
from reporttrace.tools.formatting import round_half_up
from tests.fakes.answers import make_answer, make_figure
from tests.fakes.custom_library import CustomLibrary, build_custom_library, filed
from tests.fakes.runtime import make_runtime

D = Decimal
CONTRACT_REVENUE = "Revenue from Contract with Customer, Excluding Assessed Tax"


@pytest.fixture
def nvidia(tmp_path: Path) -> Iterator[CustomLibrary]:
    built = build_custom_library(
        tmp_path,
        "NVDA",
        [2024, 2025],
        figures=[
            filed("NVDA", "eps_diluted", 2023, 2024, "1.74"),
            filed("NVDA", "eps_diluted", 2024, 2024, "11.93"),
            filed("NVDA", "eps_diluted", 2023, 2025, "0.17"),
            filed("NVDA", "eps_diluted", 2024, 2025, "1.19"),
            filed("NVDA", "eps_diluted", 2025, 2025, "2.94"),
        ],
    )
    yield built
    built.close()


@pytest.fixture
def pfizer(tmp_path: Path) -> Iterator[CustomLibrary]:
    built = build_custom_library(
        tmp_path,
        "PFE",
        [2023, 2024],
        figures=[
            filed("PFE", "revenue", 2023, 2023, "58496000000"),
            filed("PFE", "revenue", 2023, 2024, "59553000000"),
            filed("PFE", "revenue", 2024, 2024, "63627000000"),
        ],
    )
    yield built
    built.close()


def _find(context: AgentContext, line_item: str, year: int) -> str:
    return find_financial_data.func(  # type: ignore[attr-defined,no-any-return]
        line_item=line_item, fiscal_year=year, runtime=make_runtime(context)
    )


def _change(context: AgentContext, first: str, second: str) -> str:
    values = [context.evidence.figure(source) for source in (first, second)]
    return calculate.func(  # type: ignore[attr-defined,no-any-return]
        operation="percent_change",
        operands=[f"{figure.value:f}" for figure in values if figure],
        operand_sources=[first, second],
        runtime=make_runtime(context),
    )


def _sentence(text: str, *citations: str) -> AgentSentence:
    return AgentSentence(text=text, citations=list(citations), topic="the change in the figure")


def _reasons(answer: AgentAnswer, context: AgentContext) -> list[str]:
    return [
        failure.reason
        for failure in AnswerChecker(context.selection).check(answer, context.evidence).failures
    ]


# --- NVIDIA: a stock split ------------------------------------------------------------------


def test_the_approved_rule_takes_each_year_from_its_own_report(nvidia: CustomLibrary) -> None:
    both = Selection("NVDA", [2024, 2025])
    found = lookup("eps_diluted", 2024, both, nvidia.figures)
    assert [f.figure_id for f in found.figures] == ["NVDA-FIG-EPSD-FY2024-R2024"]
    assert [
        (f.source_fiscal_year, f.value) for f in found.differences[found.figures[0].figure_id]
    ] == [(2025, D("1.19"))]
    assert lookup("eps_diluted", 2025, both, nvidia.figures).differences == {}


def test_the_tool_names_the_other_value_of_a_split_adjusted_figure(nvidia: CustomLibrary) -> None:
    context = nvidia.context("NVDA", [2024, 2025])
    text = _find(context, "eps_diluted", 2024)
    assert text.startswith("[NVDA-FIG-EPSD-FY2024-R2024] Earnings per share, diluted, FY2024")
    assert "11.93 USD/shares" in text and "from the FY2024 report" in text
    assert "Different value: the FY2025 report files 1.19 USD/shares for FY2024." in text
    assert "do not calculate a change" in text
    assert [f.figure_id for f in context.evidence.figures()] == ["NVDA-FIG-EPSD-FY2024-R2024"]
    [other] = context.evidence.differences("NVDA-FIG-EPSD-FY2024-R2024")
    assert other.figure_id == "NVDA-FIG-EPSD-FY2024-R2025"


def test_values_before_and_after_a_split_are_not_compared(nvidia: CustomLibrary) -> None:
    # Mixing the two reports gives -75.36%: the number that must never reach an answer.
    wrong = compute("percent_change", [D("11.93"), D("2.94")], ["a", "b"]).result
    assert round_half_up(wrong, 2) == D("-75.36")
    context = nvidia.context("NVDA", [2024, 2025])
    _find(context, "eps_diluted", 2024)
    _find(context, "eps_diluted", 2025)
    with pytest.raises(ToolError) as error:
        _change(context, "NVDA-FIG-EPSD-FY2024-R2024", "NVDA-FIG-EPSD-FY2025-R2025")
    assert error.value.code == "NOT_COMPARABLE"
    assert "1.19" in error.value.message and "stock split" in error.value.message
    assert context.evidence.calculations() == []


def test_one_report_gives_the_comparable_change_under_the_approved_rule(
    nvidia: CustomLibrary,
) -> None:
    # Only FY2025 is selected: D1 takes FY2024 from the FY2025 report, on the same basis.
    context = nvidia.context("NVDA", [2025])
    assert "1.19 USD/shares" in _find(context, "eps_diluted", 2024)
    _find(context, "eps_diluted", 2025)
    _change(context, "NVDA-FIG-EPSD-FY2024-R2025", "NVDA-FIG-EPSD-FY2025-R2025")
    calculation = context.evidence.calculation("CALC-001")
    assert calculation is not None
    assert round_half_up(calculation.result, 2) == D("147.06")
    answer = make_answer(
        answer=[
            _sentence("Diluted EPS rose 147.1% from FY2024 to FY2025.", "CALC-001"),
            _sentence("Diluted EPS fell 75.4% from FY2024 to FY2025.", "CALC-001"),
            _sentence("Diluted EPS fell 147.1% from FY2024 to FY2025.", "CALC-001"),
        ]
    )
    assert _reasons(answer, context) == ["unsupported_number", "unsupported_number"]


def test_the_rule_proposed_in_rc_1_gives_the_comparable_change_for_two_years(
    nvidia: CustomLibrary,
) -> None:
    both = Selection("NVDA", [2024, 2025])
    evidence = EvidenceRecord()
    figures = []
    for year in (2024, 2025):
        found = lookup("eps_diluted", year, both, nvidia.figures, most_recent_report=True)
        evidence.add_figures(found.figures)
        for figure in found.figures:
            evidence.set_differences(figure.figure_id, found.differences.get(figure.figure_id, []))
        figures.extend(found.figures)
    assert [f.figure_id for f in figures] == [
        "NVDA-FIG-EPSD-FY2024-R2025",
        "NVDA-FIG-EPSD-FY2025-R2025",
    ]
    # The value of the FY2024 report is still named as a difference.
    assert [f.value for f in evidence.differences("NVDA-FIG-EPSD-FY2024-R2025")] == [D("11.93")]
    context = replace(nvidia.context("NVDA", [2024, 2025]), evidence=evidence)
    _change(context, figures[0].figure_id, figures[1].figure_id)
    calculation = evidence.calculation("CALC-001")
    assert calculation is not None and round_half_up(calculation.result, 2) == D("147.06")


def test_the_answer_says_that_the_reports_file_different_values(nvidia: CustomLibrary) -> None:
    context = nvidia.context("NVDA", [2024, 2025])
    _find(context, "eps_diluted", 2024)
    _find(context, "eps_diluted", 2025)
    old, new = "NVDA-FIG-EPSD-FY2024-R2024", "NVDA-FIG-EPSD-FY2025-R2025"
    answer = make_answer(
        answer=[
            _sentence("Diluted EPS was $11.93 in FY2024 and $2.94 in FY2025.", old, new),
            _sentence("The FY2025 report restates FY2024 diluted EPS as $1.19.", old),
            _sentence("Diluted EPS was $1.19 in FY2025.", old),
        ],
        figures=[make_figure("EPS", old), make_figure("EPS", new)],
    )
    checker = AnswerChecker(context.selection)
    result = checker.check(answer, context.evidence)
    assert [(f.item_index, f.reason) for f in result.failures] == [(2, "wrong_year")]
    shown, _ = checker.build_checked_answer(answer, result, context.evidence, False)
    assert shown.notes == [
        "The selected reports file different values of Earnings per share, diluted for FY2024: "
        "$11.93 in the FY2024 report, which this answer uses, and $1.19 in the FY2025 report. "
        "The values may not be on the same basis, for example after a restatement or a stock "
        "split."
    ]
    assert [(r.label, r.fiscal_year, r.display_value, r.source_report) for r in shown.figures] == [
        ("Earnings per share, diluted", 2024, "$11.93", 2024),
        ("Earnings per share, diluted", 2025, "$2.94", 2025),
    ]


# --- Pfizer: a restatement ------------------------------------------------------------------


def test_a_restated_revenue_is_not_compared_across_reports(pfizer: CustomLibrary) -> None:
    wrong = compute("percent_change", [D("58496000000"), D("63627000000")], ["a", "b"]).result
    assert round_half_up(wrong, 2) == D("8.77")
    context = pfizer.context("PFE", [2023, 2024])
    text = _find(context, "revenue", 2023)
    assert "58496000000 USD" in text
    assert "Different value: the FY2024 report files 59553000000 USD for FY2023." in text
    _find(context, "revenue", 2024)
    with pytest.raises(ToolError) as error:
        _change(context, "PFE-FIG-REV-FY2023-R2023", "PFE-FIG-REV-FY2024-R2024")
    assert error.value.code == "NOT_COMPARABLE"
    assert "restatement" in error.value.message


def test_the_restated_revenue_gives_the_comparable_growth(pfizer: CustomLibrary) -> None:
    context = pfizer.context("PFE", [2024])
    _find(context, "revenue", 2023)
    _find(context, "revenue", 2024)
    _change(context, "PFE-FIG-REV-FY2023-R2024", "PFE-FIG-REV-FY2024-R2024")
    calculation = context.evidence.calculation("CALC-001")
    assert calculation is not None and round_half_up(calculation.result, 2) == D("6.84")
    both = Selection("PFE", [2023, 2024])
    proposed = lookup("revenue", 2023, both, pfizer.figures, most_recent_report=True)
    assert [f.value for f in proposed.figures] == [D("59553000000")]
    approved = lookup("revenue", 2023, both, pfizer.figures)
    assert [f.value for f in approved.figures] == [D("58496000000")]


def test_values_that_differ_only_in_small_digits_are_shown_exactly(pfizer: CustomLibrary) -> None:
    context = pfizer.context("PFE", [2023, 2024])
    _find(context, "revenue", 2023)
    figure = context.evidence.figure("PFE-FIG-REV-FY2023-R2023")
    assert figure is not None
    close = replace(figure, figure_id="PFE-FIG-REV-FY2023-R2024", source_fiscal_year=2024)
    context.evidence.set_differences(figure.figure_id, [replace(close, value=D("58496400000"))])
    answer = make_answer(
        answer=[_sentence("Revenue was $58.5 billion in FY2023.", figure.figure_id)]
    )
    checker = AnswerChecker(context.selection)
    shown, _ = checker.build_checked_answer(
        answer, checker.check(answer, context.evidence), context.evidence, False
    )
    assert "58,496,000,000 USD in the FY2023 report" in shown.notes[0]
    assert "58,496,400,000 USD in the FY2024 report" in shown.notes[0]


# --- Walmart: net sales are not total revenues ----------------------------------------------


@pytest.fixture
def walmart(tmp_path: Path) -> Iterator[CustomLibrary]:
    built = build_custom_library(
        tmp_path,
        "WMT",
        [2025],
        figures=[filed("WMT", "revenue", 2025, 2025, "674538000000", filed_label=CONTRACT_REVENUE)],
    )
    yield built
    built.close()


def test_net_sales_are_not_shown_as_total_revenues(walmart: CustomLibrary) -> None:
    context = walmart.context("WMT", [2025])
    text = _find(context, "revenue", 2025)
    assert f'filed label "{CONTRACT_REVENUE}"' in text
    net_sales = "WMT-FIG-REV-FY2025-R2025"
    answer = make_answer(
        answer=[
            _sentence("Walmart's net sales were $674.5 billion in FY2025.", net_sales),
            _sentence("Walmart's revenue was $674.5 billion in FY2025.", net_sales),
            _sentence("Walmart's total revenues were $674.5 billion in FY2025.", net_sales),
            _sentence("Walmart's total revenues were $681.0 billion in FY2025.", net_sales),
        ],
        figures=[make_figure("Total revenues", net_sales)],
    )
    checker = AnswerChecker(context.selection)
    result = checker.check(answer, context.evidence)
    assert [(f.item_index, f.reason) for f in result.failures] == [
        (2, "wrong_metric"),
        (3, "unsupported_number"),
    ]
    shown, _ = checker.build_checked_answer(answer, result, context.evidence, False)
    # The row is labelled from the filed data, not with the label the model wrote.
    assert shown.figures[0].label == f'Revenue (filed as "{CONTRACT_REVENUE}")'
    assert "Total revenues" not in repr(shown)


def test_a_figure_filed_as_total_revenues_may_be_called_total_revenues() -> None:
    # U1 does not store the us-gaap concept yet (proposed change UC-2); when it does, the
    # check reads it instead of the label.
    total = filed("WMT", "revenue", 2025, 2025, "680985000000", concept="Revenues")
    contract = filed(
        "WMT",
        "revenue",
        2024,
        2025,
        "642637000000",
        concept="RevenueFromContractWithCustomerExcludingAssessedTax",
    )
    evidence = EvidenceRecord()
    evidence.add_figures([total, contract])
    evidence.set_line_item_labels({"revenue": "Revenue"})
    answer = make_answer(
        answer=[
            _sentence("Total revenues were $681.0 billion in FY2025.", total.figure_id),
            _sentence("Total revenues were $642.6 billion in FY2024.", contract.figure_id),
        ],
        figures=[make_figure("x", total.figure_id), make_figure("x", contract.figure_id)],
    )
    checker = AnswerChecker(Selection("WMT", [2025]))
    result = checker.check(answer, evidence)
    assert [(f.item_index, f.reason) for f in result.failures] == [(1, "wrong_metric")]
    shown, _ = checker.build_checked_answer(answer, result, evidence, False)
    assert [row.label for row in shown.figures] == [
        "Revenue (us-gaap Revenues)",
        "Revenue (us-gaap RevenueFromContractWithCustomerExcludingAssessedTax)",
    ]
