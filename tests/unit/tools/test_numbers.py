"""The number rules shared by ``calculate`` and the answer check (BR-U2-49 to BR-U2-52)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from reporttrace.tools.numbers import (
    ShownNumber,
    direction_of,
    find_numbers,
    find_years,
    number_matches,
    read_sentence,
    written_in,
)

D = Decimal
MINUS = chr(0x2212)


def _one(text: str) -> ShownNumber:
    [number] = find_numbers(text, mask_context=False)
    return number


# --- whole numbers --------------------------------------------------------------------------


def test_a_number_is_read_with_its_sign_currency_scale_and_percent() -> None:
    found = find_numbers("Sales rose 6.0% to $414.5 billion, or 23,495 million, EPS $6.75.")
    assert [(n.raw, n.scale, n.is_percent, n.is_currency) for n in found] == [
        ("6.0", D(1), True, False),
        ("414.5", D(10) ** 9, False, True),
        ("23,495", D(10) ** 6, False, False),
        ("6.75", D(1), False, True),
    ]
    assert found[1].text == "$414.5 billion"
    assert found[1].value == D("414500000000")


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("$999B", "999000000000"),
        ("$5bn", "5000000000"),
        ("414.5billion", "414500000000"),
        ("$5 bn", "5000000000"),
        ("$1.2M", "1200000"),
        ("3.5 trillion", "3500000000000"),
        ("$ 391,035", "391035"),
    ],
)
def test_short_and_joined_scales_are_read(text: str, value: str) -> None:
    number = _one(text)
    assert number.known_scale and number.value == D(value)


def test_a_currency_amount_with_an_unknown_suffix_never_matches() -> None:
    number = _one("$5Z")
    assert not number.known_scale
    assert not number_matches("$5Z", D(5))


@pytest.mark.parametrize(
    ("text", "negative", "signed"),
    [
        ("-2.0%", True, True),
        ("(2.0%)", True, True),
        ("(2.0)%", True, True),
        ("$(23.5) billion", True, True),
        ("-$23.5 billion", True, True),
        (f"{MINUS}4.5%", True, True),
        ("+3.1%", False, True),
        ("3.1%", False, False),
    ],
)
def test_a_minus_sign_and_accounting_brackets_make_a_number_negative(
    text: str, negative: bool, signed: bool
) -> None:
    number = _one(text)
    assert (number.negative, number.signed) == (negative, signed)


@pytest.mark.parametrize(
    "text",
    [
        "In FY2025 and fiscal 2024 the company grew.",
        "See Item 7 and Note 12 of the Form 10-K and the Form 10-Q.",
        "See AAPL-FY2025-I8N12-0004, AAPL-FIG-REV-FY2024-R2025 and CALC-001.",
        "The year ended September 27, 2025 and the report dated 2025-10-31.",
        "The 5G iPhone, COVID-19, Q4, a 5-year plan, a 10-for-1 split, the 3rd quarter.",
        "Between 2023 and 2025, and in 2024, 2025, and since 2019.",
    ],
)
def test_years_dates_labels_ids_and_names_are_not_numbers(text: str) -> None:
    assert find_numbers(text) == []


def test_a_bare_year_like_number_is_kept_but_marked() -> None:
    [number] = find_numbers("The company opened 2025 stores.")
    assert number.looks_like_a_year
    numbers, years = read_sentence("The company opened 2025 stores and earned $5 million.")
    assert [n.text for n in numbers] == ["$5 million"]
    assert [y.year for y in years] == [2025]


def test_find_years_reads_the_fiscal_years_a_text_names() -> None:
    text = "Revenue grew from FY2024 to fiscal 2025; the 2023 report and (2022) differ."
    assert [y.year for y in find_years(text)] == [2024, 2025, 2023, 2022]
    assert find_years("The year ended September 27, 2025.") == []


# --- a number in a passage (no substring matching) ------------------------------------------


@pytest.mark.parametrize(
    ("shown", "passage", "ok"),
    [
        ("$414.5 billion", "Net sales were $414.5 billion.", True),
        ("414.5 billion", "Net sales were $414.5 billion.", True),
        ("14", "Net sales were $414.5 billion.", False),
        ("14.5 billion", "Net sales were $414.5 billion.", False),
        ("$414.5 million", "Net sales were $414.5 billion.", False),
        ("$414.5", "Net sales were $414.5 billion.", False),
        ("414.5%", "Net sales were $414.5 billion.", False),
        ("2025", "Net sales rose in FY2025.", False),
        ("2025", "Net sales rose during 2025.", False),
        ("2025", "The company opened 2025 stores.", False),
        ("$999B", "Net sales were $414.5 billion.", False),
        ("$5 million", "It bought 5 million shares.", False),
        ("5 million", "It paid $5 million.", True),
        ("6%", "Sales increased 6% in the year.", True),
        ("6.0%", "Sales increased 6% in the year.", False),
        ("391,035", "Total net sales $ 391,035 383,285", True),
        ("391", "Total net sales $ 391,035 383,285", False),
        ("12", "See Note 12 for details.", False),
    ],
)
def test_a_passage_supports_only_a_whole_number_in_the_same_scale(
    shown: str, passage: str, ok: bool
) -> None:
    assert written_in(_one(shown), passage) is ok


# --- size, sign, and direction --------------------------------------------------------------


@pytest.mark.parametrize(
    ("shown", "exact", "ok"),
    [
        ("$391.0 billion", "391035000000", True),
        ("$391 billion", "391035000000", True),
        ("$391.1 billion", "391035000000", False),
        ("$391.0 million", "391035000000", False),
        ("$391.0B", "391035000000", True),
        ("391,035 million", "391035000000", True),
        ("$391.0 billion", "-391035000000", False),
        ("-$391.0 billion", "-391035000000", True),
        ("$(391.0) billion", "-391035000000", True),
        ("-$391.0 billion", "391035000000", False),
        ("a net loss of $5.0 billion", "-5000000000", True),
        ("a net loss of $5.0 billion", "5000000000", False),
        ("net income of $5.0 billion", "-5000000000", False),
    ],
)
def test_a_level_matches_only_with_its_size_and_sign(shown: str, exact: str, ok: bool) -> None:
    assert number_matches(shown, D(exact)) is ok


@pytest.mark.parametrize(
    ("shown", "exact", "ok"),
    [
        ("2.5%", "-2.46", False),
        ("-2.5%", "-2.46", True),
        ("(2.5%)", "-2.46", True),
        ("fell 2.5%", "-2.46", True),
        ("decreased 2.5%", "-2.46", True),
        ("declined by 2.5%", "-2.46", True),
        ("a decline of 2.5%", "-2.46", True),
        ("was 2.5% lower", "-2.46", True),
        ("rose 2.5%", "-2.46", False),
        ("increased 2.5%", "-2.46", False),
        ("+2.5%", "-2.46", False),
        ("2.5%", "2.46", True),
        ("grew 2.5%", "2.46", True),
        ("increased by 2.5%", "2.46", True),
        ("fell 2.5%", "2.46", False),
        ("decreased 2.5%", "2.46", False),
        ("declined 2.5%", "2.46", False),
        ("-2.5%", "2.46", False),
    ],
)
def test_a_change_matches_only_in_the_direction_the_words_say(
    shown: str, exact: str, ok: bool
) -> None:
    assert number_matches(shown, D(exact), change=True) is ok


def test_direction_words_are_read_in_the_clause_of_the_number() -> None:
    text = "Mac revenue fell while Services revenue rose 12.9%."
    [number] = find_numbers(text)
    assert direction_of(text, number).change == "up"
    text = "Revenue grew 6.0%, down from the growth of the year before."
    [number] = find_numbers(text)
    assert direction_of(text, number).change == "up"


def test_a_value_that_rounds_to_zero_has_no_sign() -> None:
    assert number_matches("0.0%", D("-0.04"), change=True)
    assert number_matches("fell 0.0%", D("0.04"), change=True)


def test_a_short_year_range_and_a_bracket_of_the_sentence_are_not_part_of_a_number() -> None:
    assert find_numbers("In the 2024-25 season sales grew.") == []
    [number] = find_numbers("Sales grew (by 6.0%) in the year.")
    assert number.text == "6.0%" and not number.negative
    [number] = find_numbers("Sales were flat (up 5) overall.")
    assert number.text == "5" and not number.negative
