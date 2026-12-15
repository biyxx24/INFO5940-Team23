from __future__ import annotations

from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from reporttrace.agent.checking import number_matches, quote_in_passage
from reporttrace.tools.formatting import display_value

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
