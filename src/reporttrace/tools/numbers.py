"""Finding numbers in text and matching a shown number with an exact value.

``calculate`` uses these rules for quoted figures and the answer check uses them for every
number of an answer, so the tool and the check cannot disagree (BR-U2-49 to BR-U2-52).

A number is always a whole token: ``14`` is not a number of ``414.5``, and ``2025`` is not a
number of ``FY2025``. Its sign, currency sign, percent sign, and scale (``million``, ``B``, ...)
belong to it and take part in every comparison.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, localcontext

MIN_YEAR, MAX_YEAR = 1990, 2100

SCALES: dict[str, Decimal] = {
    "thousand": Decimal(10) ** 3,
    "million": Decimal(10) ** 6,
    "billion": Decimal(10) ** 9,
    "trillion": Decimal(10) ** 12,
}
# Scales written directly after the digits, for example ``$999B`` or ``5bn``.
_ATTACHED_SCALES: dict[str, Decimal] = {
    **SCALES,
    "k": SCALES["thousand"],
    "m": SCALES["million"],
    "mm": SCALES["million"],
    "mn": SCALES["million"],
    "b": SCALES["billion"],
    "bn": SCALES["billion"],
    "t": SCALES["trillion"],
    "tn": SCALES["trillion"],
}
# Scales that follow the digits after one space, for example ``$5 billion`` or ``$5 bn``.
_SPACED_SCALES: dict[str, Decimal] = {
    **SCALES,
    "bn": SCALES["billion"],
    "mn": SCALES["million"],
}

_MINUS = "\u2212-"  # the hyphen stands last, so it is literal in a character class
_MASK = "\x00"
_YEAR = r"(?:199\d|20\d{2}|2100)"
_NOT_A_VALUE = r"(?![.,]\d|\s?%|\s(?:percent|thousand|million|billion|trillion|bn|mn)\b)"
_MONTH = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?"
    r"|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?"
)
_LIST = rf"\s*(?:,\s*(?:and|or)?|and|or|to|through|versus|vs\.?|[\u2013/{_MINUS}])\s*"

_NUMBER_RE = re.compile(
    rf"""
    (?<![\w.,])                                  # not inside a word or another number
    (?P<prefix>[($+{_MINUS}]{{0,3}})             # sign, currency sign, accounting bracket
    (?:(?<=\$)[ \xa0])?                         # a table may print "$ 391,035"
    (?P<digits>\d{{1,3}}(?:,\d{{3}})+|\d+)
    (?P<fraction>\.\d+)?
    (?P<attached>[A-Za-z]+)?                     # letters joined to the digits: 999B, 5bn
    (?P<close>\))?
    (?:
        \s?(?P<percent>%|percent\b|percentage\s+points?\b)
      | \s(?P<scale>thousand|million|billion|trillion|bn|mn)\b
    )?
    (?P<close2>\))?
    """,
    re.VERBOSE | re.IGNORECASE,
)

# Text whose digits are not values. Each match is replaced by a mask of the same length.
_ID_RE = re.compile(
    r"[A-Z]{1,5}-FY\d{4}-[A-Z0-9]{4,8}-\d{4}|[A-Z]{1,5}-FIG-[A-Z0-9]{2,12}-FY\d{4}-R\d{4}|CALC-\d{3}"
)
_PLAIN_MASKS = [
    re.compile(r"\[[^\]]*\]"),  # anything in square brackets, such as a citation
    _ID_RE,
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),  # ISO dates
    re.compile(rf"\b{_MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+{_YEAR})?\b"),  # January 31, 2025
    re.compile(rf"\b\d{{1,2}}\s+{_MONTH}(?:\s+{_YEAR})?(?!\w)"),  # 31 January 2025
    re.compile(rf"\b{_MONTH}\s+{_YEAR}\b"),  # January 2025
    re.compile(r"\b(?:10-K|10-Q|8-K|20-F)(?:/A)?(?!\w)", re.IGNORECASE),  # form names
    re.compile(r"\b\d+(?:st|nd|rd|th)\b", re.IGNORECASE),  # ordinals
    re.compile(  # Item 7, Note 12, Notes 3 and 4
        rf"\b(?:Items?|Notes?|Parts?)\s+\d+[A-Z]?(?:{_LIST}\d+[A-Z]?\b)*", re.IGNORECASE
    ),
]
# A fiscal year named as such. Only the year (each group) is masked.
_YEAR_MASKS = [
    re.compile(rf"\bFY\s?({_YEAR})\b", re.IGNORECASE),
    re.compile(rf"\bfiscal(?:\s+years?)?\s+({_YEAR})\b", re.IGNORECASE),
    re.compile(rf"\(({_YEAR})\)"),
    re.compile(rf"(?<![\w.,$])({_YEAR})[\u2013/{_MINUS}]({_YEAR})\b{_NOT_A_VALUE}"),  # 2024-2025
    re.compile(  # a year after a word that confirms it is a year
        r"\b(?:in|since|during|of|from|to|through|until|and|or|between|for|by|before|after"
        r"|versus|vs\.?|than|years?|calendar|ended|ending)\s+"
        rf"({_YEAR})\b{_NOT_A_VALUE}",
        re.IGNORECASE,
    ),
    re.compile(  # a year before a word that confirms it is a year
        rf"(?<![\w.,$])({_YEAR})(?=\s+(?:annual\s+report|report|form|fiscal|results|filing)\b)",
        re.IGNORECASE,
    ),
]
_YEAR_SHORT_RANGE = re.compile(rf"(?<![\w.,$]){_YEAR}[\u2013/{_MINUS}]\d{{2}}\b")  # 2024-25
# A year next to a confirmed year in a list or a range: "in 2023, 2024, and 2025".
_YEAR_AFTER_YEAR = re.compile(rf"{_MASK}{{4}}{_LIST}({_YEAR})\b{_NOT_A_VALUE}", re.IGNORECASE)
_YEAR_BEFORE_YEAR = re.compile(
    rf"(?<![\w.,$])({_YEAR}){_LIST}(?:FY\s?)?{_MASK}{{4}}", re.IGNORECASE
)


def word_set(words: str) -> frozenset[str]:
    """Return the words of a space-separated list as a set."""
    return frozenset(words.split())


# Words that say which way a value moved, and words that say a level is below zero.
_UP_WORDS = word_set(
    "up increase increases increased increasing grew grow grows growing growth rose rise rises "
    "risen rising higher gain gains gained climbed climb jumped surged improved improvement "
    "expanded expansion"
)
_DOWN_WORDS = word_set(
    "down decrease decreases decreased decreasing decline declines declined declining fell fall "
    "falls fallen falling drop drops dropped dropping lower lowered reduced reduction shrank "
    "shrunk contracted contraction slid slipped"
)
_NEGATIVE_WORDS = word_set("loss losses negative deficit")
_CLAUSE_BREAK = re.compile(r"[;:]|,(?!\d)|\b(?:and|but|while|whereas)\b", re.IGNORECASE)
_WORD_RE = re.compile(r"[A-Za-z]+")
_WORDS_BEFORE, _WORDS_AFTER = 6, 3


@dataclass(frozen=True)
class ShownNumber:
    """One number as written in a text.

    ``digits`` is the number without its sign and scale; ``value`` multiplies it by the scale.
    ``negative`` is true for a minus sign or accounting brackets; ``signed`` for any written
    sign. ``known_scale`` is false when a currency amount ends in letters that are no scale,
    for example ``$5Z``; such a number never matches anything.
    """

    raw: str
    digits: Decimal
    decimals: int
    scale: Decimal
    is_percent: bool
    is_currency: bool
    negative: bool = False
    signed: bool = False
    start: int = 0
    end: int = 0
    text: str = ""
    known_scale: bool = True

    @property
    def value(self) -> Decimal:
        """The number after its scale word, without its sign."""
        return self.digits * self.scale

    @property
    def signed_value(self) -> Decimal:
        """The number after its scale word, with its sign."""
        return -self.value if self.negative else self.value

    @property
    def looks_like_a_year(self) -> bool:
        """True for a bare four-digit number from 1990 to 2100, which may be a year."""
        return (
            self.decimals == 0
            and self.scale == 1
            and not (self.is_percent or self.is_currency or self.signed)
            and len(self.raw) == 4
            and MIN_YEAR <= self.digits <= MAX_YEAR
        )


@dataclass(frozen=True)
class YearMention:
    """A fiscal year named in a text, with its place."""

    year: int
    start: int
    end: int


@dataclass(frozen=True)
class Direction:
    """What the words around a number say about it."""

    change: str | None  # "up", "down", or None
    below_zero: bool  # a word such as "loss" or "negative" stands next to the number


def _mask(text: str, start: int, end: int) -> str:
    return text[:start] + _MASK * (end - start) + text[end:]


def _mask_context(text: str) -> tuple[str, list[YearMention]]:
    """Mask what the context confirms as an ID, a date, a section number, or a year."""
    for pattern in _PLAIN_MASKS:
        for match in pattern.finditer(text):
            text = _mask(text, match.start(), match.end())
    years: list[YearMention] = []
    for pattern in _YEAR_MASKS:
        for match in pattern.finditer(text):
            for group in range(1, (match.lastindex or 0) + 1):
                years.append(
                    YearMention(int(match.group(group)), match.start(group), match.end(group))
                )
                text = _mask(text, match.start(group), match.end(group))
    for match in _YEAR_SHORT_RANGE.finditer(text):
        text = _mask(text, match.start(), match.end())
    changed = True
    while changed:
        changed = False
        for pattern in (_YEAR_AFTER_YEAR, _YEAR_BEFORE_YEAR):
            found = pattern.search(text)
            if found:
                years.append(YearMention(int(found.group(1)), found.start(1), found.end(1)))
                text = _mask(text, found.start(1), found.end(1))
                changed = True
    return text, sorted(years, key=lambda mention: mention.start)


def find_years(text: str) -> list[YearMention]:
    """Return the fiscal years that a text names, in the order they appear.

    A year counts when it is written as ``FY2025`` or ``fiscal 2025``, or when the word before
    or after it confirms it (``in 2025``, ``the 2025 report``). The year of a date is not a
    fiscal year mention.
    """
    return _mask_context(text)[1]


def find_numbers(text: str, *, mask_context: bool = True) -> list[ShownNumber]:
    """Return every number written in a text (BR-U2-49).

    With ``mask_context`` the digits of IDs, dates, section numbers, form names, ordinals, and
    confirmed years are left out. Digits joined to a word (``Q4``, ``COVID-19``, ``5-year``,
    ``5G``) are never numbers.
    """
    scanned = _mask_context(text)[0] if mask_context else text
    numbers: list[ShownNumber] = []
    for match in _NUMBER_RE.finditer(scanned):
        prefix = match.group("prefix")
        fraction = match.group("fraction") or ""
        value_end = match.end("fraction") if fraction else match.end("digits")
        if not prefix and re.search(rf"[A-Za-z][{_MINUS}]$", scanned[: match.start()]):
            continue  # COVID-19, F-150
        if re.match(rf"[{_MINUS}][A-Za-z]", scanned[value_end:]):
            continue  # 5-year, 10-for-1
        attached = (match.group("attached") or "").lower()
        currency = "$" in prefix
        scale, known_scale = Decimal(1), True
        if attached in _ATTACHED_SCALES:
            scale = _ATTACHED_SCALES[attached]
        elif attached and attached != "x":  # a multiple such as 2x is the plain number 2
            if not currency:
                continue  # 5G, 3D: a name, not a value
            known_scale = False
        spaced = (match.group("scale") or "").lower()
        if spaced:
            scale = scale * _SPACED_SCALES[spaced]
        bracketed = "(" in prefix and bool(match.group("close") or match.group("close2"))
        negative = any(sign in prefix for sign in _MINUS) or bracketed
        # A bracket that does not enclose the number belongs to the sentence, not the number.
        start = match.start() if bracketed else match.start() + prefix.rfind("(") + 1
        end = match.end()
        if not bracketed:
            for group in ("close2", "close"):
                if match.group(group):
                    end = match.start(group)
        written = match.group("digits") + fraction
        numbers.append(
            ShownNumber(
                raw=written,
                digits=Decimal(written.replace(",", "")),
                decimals=max(len(fraction) - 1, 0),
                scale=scale,
                is_percent=bool(match.group("percent")),
                is_currency=currency,
                negative=negative,
                signed=negative or "+" in prefix,
                start=start,
                end=end,
                text=text[start:end],
                known_scale=known_scale,
            )
        )
    return numbers


def read_sentence(text: str) -> tuple[list[ShownNumber], list[YearMention]]:
    """Return the numbers to check and the years named in a sentence of an answer.

    A bare four-digit number from 1990 to 2100 that no word confirms as a year ("2025 was a
    strong year") is still read as a year, not as a value: it is never checked as a number and
    it can never support one (see ``same_as_written``).
    """
    years = find_years(text)
    numbers: list[ShownNumber] = []
    for number in find_numbers(text):
        if number.looks_like_a_year:
            years.append(YearMention(int(number.digits), number.start, number.end))
        else:
            numbers.append(number)
    return numbers, sorted(years, key=lambda mention: mention.start)


def clause_of(text: str, start: int, end: int) -> tuple[int, int]:
    """Return the bounds of the clause around a span of a sentence (see ``direction_of``)."""
    left = 0
    for match in _CLAUSE_BREAK.finditer(text, 0, start):
        left = match.end()
    after = _CLAUSE_BREAK.search(text, end)
    return left, after.start() if after else len(text)


def rounded_as_shown(number: ShownNumber, exact: Decimal) -> Decimal:
    """Divide the exact value by the scale shown and round half up to the decimals shown."""
    with localcontext() as context:
        context.prec = 60
        quantum = Decimal(1).scaleb(-number.decimals)
        return (exact / number.scale).quantize(quantum, rounding=ROUND_HALF_UP)


def direction_of(text: str, number: ShownNumber) -> Direction:
    """Read the direction words in the clause of a number (BR-U2-51).

    The clause ends at a comma, a semicolon, a colon, or one of the words and, but, while,
    whereas. Up to six words before the number and three after it are read; the nearest
    direction word counts, and a word before the number wins a tie. A word such as "loss" or
    "negative" next to the number always means down.
    """
    left, right = clause_of(text, number.start, number.end)
    words_before = [w.lower() for w in _WORD_RE.findall(text[left : number.start])]
    words_before = words_before[-_WORDS_BEFORE:]
    words_after = [w.lower() for w in _WORD_RE.findall(text[number.end : right])][:_WORDS_AFTER]
    candidates = [(float(gap), word) for gap, word in enumerate(reversed(words_before))]
    candidates += [(gap + 0.5, word) for gap, word in enumerate(words_after)]
    change: str | None = None
    for _, word in sorted(candidates):
        if word in _UP_WORDS or word in _DOWN_WORDS:
            change = "up" if word in _UP_WORDS else "down"
            break
    below_zero = any(word in _NEGATIVE_WORDS for word in words_before[-3:] + words_after[:2])
    return Direction(change="down" if below_zero else change, below_zero=below_zero)


def fits(number: ShownNumber, exact: Decimal, direction: Direction, *, change: bool) -> bool:
    """True when a shown number states the exact value, with its sign (BR-U2-50, BR-U2-51).

    The size must equal the exact value rounded to the precision shown (FR-6.6). A written
    sign must be the sign of the value. Without a sign the words decide: a change (the result
    of ``difference`` or ``percent_change``) must go the way the words say and may be written
    plainly only when it is positive; a level below zero needs a word such as "loss", and a
    level above zero must not have one.
    """
    if not number.known_scale:
        return False
    rounded = rounded_as_shown(number, exact)
    if abs(rounded) != number.digits:
        return False
    if rounded == 0:
        return True
    if number.signed:
        return (rounded < 0) == number.negative
    if change:
        return rounded < 0 if direction.change == "down" else rounded > 0
    return direction.below_zero if rounded < 0 else not direction.below_zero


def number_matches(shown: str, exact: Decimal, *, change: bool = False) -> bool:
    """True when ``shown`` holds exactly one number and it states ``exact`` (FR-6.6).

    ``change`` says that the exact value is a change, so that words such as "fell" in ``shown``
    are read as its direction.
    """
    numbers = find_numbers(shown, mask_context=False)
    if len(numbers) != 1:
        return False
    return fits(numbers[0], exact, direction_of(shown, numbers[0]), change=change)


def same_as_written(number: ShownNumber, other: ShownNumber) -> bool:
    """True when two numbers are the same as written: digits, decimals, scale, and percent.

    A currency sign on ``number`` must also be on ``other``. A bare four-digit number that may
    be a year never counts as ``other``.
    """
    return (
        number.known_scale
        and other.known_scale
        and not other.looks_like_a_year
        and number.digits == other.digits
        and number.decimals == other.decimals
        and number.scale == other.scale
        and number.is_percent == other.is_percent
        and (other.is_currency or not number.is_currency)
    )


def written_in(number: ShownNumber, text: str) -> bool:
    """True when the text holds the number as a whole number with the same scale (BR-U2-52)."""
    return any(same_as_written(number, other) for other in find_numbers(text))
