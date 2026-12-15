from __future__ import annotations

from decimal import Decimal

from hypothesis import assume, given
from hypothesis import strategies as st

from reporttrace.agent.answer_schema import AgentSentence
from reporttrace.agent.checking import AnswerChecker, number_matches, quote_in_passage
from reporttrace.agent.context import EvidenceRecord
from reporttrace.domain import Selection
from reporttrace.tools.formatting import display_value
from reporttrace.tools.numbers import find_numbers, written_in
from tests.fakes.answers import make_answer
from tests.fakes.custom_library import filed

WORDS = st.lists(
    st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=2, max_size=8), min_size=8, max_size=30
)


@given(
    st.decimals(
        min_value=-(10**13), max_value=10**13, allow_nan=False, allow_infinity=False, places=2
    )
)
def test_a_shown_figure_matches_its_exact_value(value: Decimal) -> None:
    for unit in ("USD", "USD/shares", "%"):
        assert number_matches(display_value(value, unit), value)


@given(WORDS, st.data())
def test_a_quote_cut_from_the_passage_is_found(words: list[str], data: st.DataObject) -> None:
    start = data.draw(st.integers(0, len(words) - 4))
    end = data.draw(st.integers(start + 3, len(words)))
    gaps = data.draw(
        st.lists(
            st.sampled_from([" ", "  ", "\n", "\u00a0"]), min_size=len(words), max_size=len(words)
        )
    )
    passage = "".join(w + g for w, g in zip(words, gaps, strict=True))
    quote = "\u201c" + " ".join(words[start:end]) + "\u201d"
    assert quote_in_passage(quote, passage)


@given(WORDS, st.data())
def test_a_quote_with_one_changed_word_is_not_found(words: list[str], data: st.DataObject) -> None:
    start = data.draw(st.integers(0, len(words) - 4))
    end = data.draw(st.integers(start + 3, len(words)))
    quoted = words[start:end]
    spot = data.draw(st.integers(0, len(quoted) - 1))
    quoted[spot] = "ZZZZ"
    assert not quote_in_passage(" ".join(quoted), " ".join(words))


# --- Peer review UC-3: reverse properties, the check must refuse wrong numbers --------------

MONEY = st.decimals(min_value=1, max_value=10**13, allow_nan=False, allow_infinity=False, places=2)
REVENUE = "AAPL-FIG-REV-FY2025-R2025"


@given(MONEY)
def test_a_shown_figure_never_matches_the_value_with_the_opposite_sign(value: Decimal) -> None:
    for unit in ("USD", "USD/shares", "%"):
        shown, negative = display_value(value, unit), display_value(-value, unit)
        assert number_matches(shown, value) and number_matches(negative, -value)
        assert not number_matches(shown, -value)
        assert not number_matches(negative, value)
        # As a change, the plain number is a rise: it never states a fall.
        assert not number_matches(shown, -value, change=True)
        assert number_matches(f"fell {shown}", -value, change=True)
        assert not number_matches(f"fell {shown}", value, change=True)


@given(st.decimals(min_value=10**9, max_value=10**13, places=0, allow_nan=False))
def test_a_figure_shown_in_another_scale_does_not_match(value: Decimal) -> None:
    shown = display_value(value, "USD")
    assert shown.endswith(" billion") and number_matches(shown, value)
    for other in ("million", "thousand", "trillion"):
        assert not number_matches(shown.replace("billion", other), value)
    assert not number_matches(shown.replace(" billion", ""), value)
    assert not number_matches(shown.replace("$", "").replace(" billion", "%"), value)


@given(MONEY, st.sampled_from([Decimal(2), Decimal(10), Decimal("0.1")]))
def test_a_shown_figure_does_not_match_a_value_several_times_larger_or_smaller(
    value: Decimal, factor: Decimal
) -> None:
    for unit in ("USD", "USD/shares"):
        assert not number_matches(display_value(value, unit), value * factor)


@given(st.integers(min_value=10**4, max_value=10**12), st.data())
def test_a_number_cut_from_a_longer_number_is_not_in_the_passage(
    whole: int, data: st.DataObject
) -> None:
    passage = f"Net sales were ${whole:,} million in the year, as Note 12 explains."
    digits = str(whole)
    start = data.draw(st.integers(0, len(digits) - 1))
    end = data.draw(st.integers(start + 1, len(digits)))
    part = digits[start:end]
    assume(part != digits and not part.startswith("0"))
    for shown in (part, f"${part}", f"${part} million", f"{part} million"):
        [number] = find_numbers(shown, mask_context=False)
        assert not written_in(number, passage)
    [number] = find_numbers(f"${whole:,} million", mask_context=False)
    assert written_in(number, passage)


@given(
    st.decimals(min_value=10**6, max_value=10**13, places=0, allow_nan=False),
    st.decimals(min_value=-(10**13), max_value=10**13, places=0, allow_nan=False),
)
def test_a_sentence_passes_only_when_its_number_states_the_cited_figure(
    value: Decimal, stated: Decimal
) -> None:
    evidence = EvidenceRecord()
    evidence.add_figures([filed("AAPL", "revenue", 2025, 2025, f"{value:f}")])
    checker = AnswerChecker(Selection("AAPL", [2025]))

    def passes(amount: Decimal) -> bool:
        text = f"Revenue was {display_value(amount, 'USD')} in FY2025."
        sentence = AgentSentence(text=text, citations=[REVENUE], topic="revenue")
        return checker.check(make_answer(answer=[sentence]), evidence).passed

    assert passes(value)
    assert not passes(-value)
    assert passes(stated) is number_matches(display_value(stated, "USD"), value)
