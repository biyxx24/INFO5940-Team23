"""Split parsed sections into passages with evidence IDs (FR-1.5)."""

from __future__ import annotations

import re

from reporttrace.domain import Filing, Passage
from reporttrace.ingestion.parser import ParsedSection, section_code

MAX_PASSAGE_CHARS = 1500
SENTENCE_END_RE = re.compile(r"(?<=[.?!])\s+")


def evidence_id(ticker: str, fiscal_year: int, label: str, position: int) -> str:
    """Return the evidence ID of a passage, for example ``AAPL-FY2025-ITEM1A-0003``."""
    return f"{ticker}-FY{fiscal_year}-{section_code(label)}-{position:04d}"


def _pieces(paragraph: str, limit: int) -> list[str]:
    """Split one long paragraph at sentence ends, and a long sentence at spaces."""
    if len(paragraph) <= limit:
        return [paragraph]
    pieces: list[str] = []
    current = ""
    for sentence in SENTENCE_END_RE.split(paragraph):
        while len(sentence) > limit:
            cut = sentence.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            if current:
                pieces.append(current)
                current = ""
            pieces.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        candidate = f"{current} {sentence}".strip()
        if len(candidate) > limit and current:
            pieces.append(current)
            current = sentence
        else:
            current = candidate
    if current:
        pieces.append(current)
    return [p for p in pieces if p]


class PassageSplitter:
    """Join paragraphs into passages of at most ``max_chars`` characters (BR-U1-15)."""

    def __init__(self, max_chars: int = MAX_PASSAGE_CHARS) -> None:
        self._max = max_chars

    def split_texts(self, paragraphs: list[str]) -> list[str]:
        """Return the passage texts of one section, in order."""
        texts: list[str] = []
        current = ""
        for paragraph in paragraphs:
            for piece in _pieces(paragraph, self._max):
                candidate = f"{current}\n\n{piece}" if current else piece
                if len(candidate) > self._max and current:
                    texts.append(current)
                    current = piece
                else:
                    current = candidate
        if current:
            texts.append(current)
        return texts

    def split(self, filing: Filing, sections: list[ParsedSection]) -> list[Passage]:
        """Split sections into passages and give each an evidence ID (FR-1.5)."""
        passages: list[Passage] = []
        for section in sections:
            for position, text in enumerate(self.split_texts(section.paragraphs)):
                passages.append(
                    Passage(
                        evidence_id=evidence_id(
                            filing.ticker, filing.fiscal_year, section.label, position
                        ),
                        ticker=filing.ticker,
                        fiscal_year=filing.fiscal_year,
                        section=section.label,
                        position=position,
                        text=text,
                        filing_url=filing.filing_url,
                    )
                )
        return passages
