"""Plain wording for the topics and the suggestions of an answer (C6, U3; UC-7).

The answer check of U2 shows no gap topic and no suggestion that holds a digit or a
quotation mark: the topic becomes a general line, and the suggestion is removed. A model
still writes a fiscal year into them now and then. Before the check, this module writes such
a year in words that depend on the selection, such as the selected fiscal year, and takes
the quotation marks out. It changes no sentence, no figure, and no quote of the answer, and
a text that still holds a digit afterwards is left to the answer check.
"""

from __future__ import annotations

import re

from reporttrace.agent.answer_schema import AgentAnswer, AgentSentence
from reporttrace.domain import Selection

_YEAR = re.compile(
    r"(?:\bFY\s?|\bfiscal\s+(?:years?\s+)?)?(?<![\d,.$-])((?:19|20)\d{2})(?![\d,]|\.\d|-)",
    re.IGNORECASE,
)
_ANNUAL_REPORT = re.compile(r"\b(?:Form\s+)?10-K\b", re.IGNORECASE)
_QUOTATION_MARKS = re.compile('["“”„″]')
_DOUBLE_ARTICLE = re.compile(r"\b(the|a|an)\s+the\b", re.IGNORECASE)

SELECTED_YEAR = "the selected fiscal year"
PREVIOUS_YEAR = "the previous fiscal year"
LATEST_YEAR = "the latest selected fiscal year"
EARLIEST_YEAR = "the earliest selected fiscal year"
MIDDLE_YEAR = "the middle selected fiscal year"
OTHER_YEAR = "another fiscal year"


def year_words(year: int, selection: Selection) -> str:
    """The words that stand for a fiscal year in a topic or a suggestion."""
    selected = sorted(selection.fiscal_years)
    if year in selected:
        if len(selected) == 1:
            return SELECTED_YEAR
        if year == selected[-1]:
            return LATEST_YEAR
        return EARLIEST_YEAR if year == selected[0] else MIDDLE_YEAR
    if selected and year == selected[0] - 1:
        return PREVIOUS_YEAR
    return OTHER_YEAR


def plain_text(text: str, selection: Selection) -> str:
    """One topic or suggestion without year numbers and quotation marks."""
    if not re.search(r"\d|[\"“”„″]", text):
        return text
    plain = _ANNUAL_REPORT.sub("annual report", text)
    plain = _YEAR.sub(lambda match: year_words(int(match.group(1)), selection), plain)
    plain = _QUOTATION_MARKS.sub("", plain)
    plain = _DOUBLE_ARTICLE.sub(lambda match: match.group(1), plain)
    return " ".join(plain.split())


def _sentence(sentence: AgentSentence, selection: Selection) -> AgentSentence:
    return sentence.model_copy(update={"topic": plain_text(sentence.topic, selection)})


def plain_wording(answer: AgentAnswer, selection: Selection) -> AgentAnswer:
    """The answer with plain topics and suggestions (BR-U3-106).

    Only the topics of the sentences, the quotes, and the gaps, and the suggestions are
    rewritten. The same object is returned when nothing changes.
    """
    plain = answer.model_copy(
        update={
            "answer": [_sentence(sentence, selection) for sentence in answer.answer],
            "quotes": [
                quote.model_copy(update={"topic": plain_text(quote.topic, selection)})
                for quote in answer.quotes
            ],
            "comparison": [
                row.model_copy(
                    update={
                        "cells": [
                            cell.model_copy(
                                update={
                                    "sentences": [
                                        _sentence(sentence, selection)
                                        for sentence in cell.sentences
                                    ]
                                }
                            )
                            for cell in row.cells
                        ]
                    }
                )
                for row in answer.comparison
            ],
            "not_found": [
                gap.model_copy(update={"topic": plain_text(gap.topic, selection)})
                for gap in answer.not_found
            ],
            "suggestions": [plain_text(text, selection) for text in answer.suggestions],
        }
    )
    return answer if plain == answer else plain
