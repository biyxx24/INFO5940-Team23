"""The structured answer that the agent writes (U2, ``response_format``).

Every field has a description; LangChain passes the schema, with these descriptions, to the
model. The answer check (``agent/checking.py``) decides what of it is shown.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class AgentSentence(BaseModel):
    """One sentence that states something about the reports."""

    text: str = Field(
        min_length=1,
        max_length=600,
        description="One sentence in plain English. Numbers must come from the cited items.",
    )
    citations: list[str] = Field(
        min_length=1,
        max_length=6,
        description="IDs of the passages, figures, or calculations that support the sentence.",
    )
    topic: str = Field(
        min_length=1,
        max_length=120,
        description="A short neutral phrase naming what the sentence is about, with no claim "
        "and no numbers, for example 'the cause of the gross margin change'.",
    )


class AgentFigure(BaseModel):
    """One figure for the Figures part."""

    label: str = Field(min_length=1, max_length=120, description="A short label, e.g. 'Revenue'.")
    source_id: str = Field(
        description="A figure ID or calculation ID. For a figure that appears only in the report "
        "text, the evidence ID of the passage that contains it."
    )
    quoted_text: str | None = Field(
        default=None,
        max_length=200,
        description="Only for a figure quoted from a passage: its exact words, e.g. '$1.2 bn'.",
    )


class AgentQuote(BaseModel):
    """One quote from a passage."""

    text: str = Field(
        min_length=1,
        max_length=600,
        description="Words copied exactly from the passage, at least three words, no '...'.",
    )
    evidence_id: str = Field(description="The evidence ID of the passage quoted.")
    topic: str = Field(min_length=1, max_length=120, description="A short neutral topic phrase.")


class AgentComparisonCell(BaseModel):
    """The sentences about one fiscal year in a comparison row."""

    fiscal_year: int = Field(description="One of the selected fiscal years.")
    sentences: list[AgentSentence] = Field(
        default_factory=list, description="Sentences that cite items of this fiscal year only."
    )


class AgentComparisonRow(BaseModel):
    """One aspect compared across the selected years."""

    aspect: str = Field(min_length=1, max_length=120, description="What is compared.")
    status: Literal["changed", "same", "only_some_years"] = Field(
        description="Whether the aspect changed, stayed the same, or appears only in some years."
    )
    cells: list[AgentComparisonCell] = Field(description="One cell per selected fiscal year.")


class AgentGap(BaseModel):
    """A part of the question that the selected reports do not answer."""

    topic: str = Field(
        min_length=1, max_length=120, description="A short neutral phrase with no claim."
    )


class AgentAnswer(BaseModel):
    """The whole answer to one question."""

    scope: Literal["answered", "outside_reports", "other_company"] = Field(
        description="'outside_reports' for investment advice, forecasts, or price targets; "
        "'other_company' when the question is about a company that is not selected."
    )
    answer: list[AgentSentence] = Field(
        default_factory=list, max_length=5, description="Two to five sentences."
    )
    figures: list[AgentFigure] = Field(default_factory=list)
    quotes: list[AgentQuote] = Field(default_factory=list)
    comparison: list[AgentComparisonRow] = Field(
        default_factory=list, description="Only when two or three years are selected."
    )
    not_found: list[AgentGap] = Field(default_factory=list)
    suggestions: list[str] = Field(
        default_factory=list, max_length=3, description="Follow-up questions the user could ask."
    )
