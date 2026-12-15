"""The structured answer that the agent writes (U2, ``response_format``).

Every field has a description; LangChain passes the schema, with these descriptions, to the
model. The answer check (``agent/checking.py``) decides what of it is shown.

The schema is written so that a provider can enforce it strictly (BR-U2-65): every field is
required, a field that may be empty is a list or is nullable, no object accepts other fields,
and the schema uses no default values and no length keywords. The limits that the schema
cannot carry (how many sentences, how long a text) are named in the descriptions and enforced
by the answer check.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AnswerPart(BaseModel):
    """Base of every part of the answer: no field may be left out and none may be added."""

    model_config = ConfigDict(extra="forbid")


class AgentSentence(AnswerPart):
    """One sentence that states something about the reports."""

    text: str = Field(
        description="One sentence in plain English, at most 600 characters. Numbers must come "
        "from the cited items, with the fiscal year and the line item they belong to."
    )
    citations: list[str] = Field(
        description="At least one ID of a passage, figure, or calculation that supports the "
        "sentence, and at most six."
    )
    topic: str = Field(
        description="A short neutral phrase naming what the sentence is about, with no claim "
        "and no numbers, for example 'the cause of the gross margin change'."
    )


class AgentFigure(AnswerPart):
    """One figure for the Figures part."""

    label: str = Field(
        description="A short label, e.g. 'Revenue growth'. For a filed figure the label shown "
        "is taken from the filed data."
    )
    source_id: str = Field(
        description="A figure ID or calculation ID. For a figure that appears only in the report "
        "text, the evidence ID of the passage that contains it."
    )
    quoted_text: str | None = Field(
        description="null for a filed figure or a calculation. Only for a figure quoted from a "
        "passage: the number exactly as written there, with its currency sign and scale, "
        "e.g. '$1.2 billion'; at most 200 characters."
    )


class AgentQuote(AnswerPart):
    """One quote from a passage."""

    text: str = Field(
        description="Words copied exactly from the passage: at least three words, at most 600 "
        "characters, no '...'."
    )
    evidence_id: str = Field(description="The evidence ID of the passage quoted.")
    topic: str = Field(description="A short neutral topic phrase.")


class AgentComparisonCell(AnswerPart):
    """The sentences about one fiscal year in a comparison row."""

    fiscal_year: int = Field(description="One of the selected fiscal years.")
    sentences: list[AgentSentence] = Field(
        description="Sentences that cite items of this fiscal year only. An empty list when the "
        "report of this year says nothing on the aspect."
    )


class AgentComparisonRow(AnswerPart):
    """One aspect compared across the selected years."""

    aspect: str = Field(description="What is compared, in a short neutral phrase.")
    status: Literal["changed", "same", "only_some_years"] = Field(
        description="Whether the aspect changed, stayed the same, or appears only in some years."
    )
    cells: list[AgentComparisonCell] = Field(description="One cell per selected fiscal year.")


class AgentGap(AnswerPart):
    """A part of the question that the selected reports do not answer."""

    topic: str = Field(description="A short neutral phrase with no claim and no numbers.")


class AgentAnswer(AnswerPart):
    """The whole answer to one question. Every list is given; a list with nothing is empty."""

    scope: Literal["answered", "outside_reports", "other_company"] = Field(
        description="'outside_reports' for investment advice, forecasts, or price targets; "
        "'other_company' when the question is about a company that is not selected."
    )
    answer: list[AgentSentence] = Field(description="Two to five sentences.")
    figures: list[AgentFigure] = Field(description="The figures the answer uses; may be empty.")
    quotes: list[AgentQuote] = Field(description="Quotes from the reports; may be empty.")
    comparison: list[AgentComparisonRow] = Field(
        description="Only when two or three years are selected; otherwise an empty list."
    )
    not_found: list[AgentGap] = Field(
        description="What the selected reports do not answer; may be empty."
    )
    suggestions: list[str] = Field(
        description="At most three follow-up questions the user could ask, with no numbers."
    )
