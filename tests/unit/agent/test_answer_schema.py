from __future__ import annotations

import pytest
from pydantic import ValidationError

from reporttrace.agent.answer_schema import AgentAnswer, AgentSentence


def test_a_sentence_needs_at_least_one_citation() -> None:
    with pytest.raises(ValidationError):
        AgentSentence(text="Revenue grew.", citations=[], topic="revenue growth")


def test_the_answer_part_holds_at_most_five_sentences() -> None:
    sentence = AgentSentence(text="x", citations=["CALC-001"], topic="t")
    with pytest.raises(ValidationError):
        AgentAnswer(scope="answered", answer=[sentence] * 6)


def test_scope_is_one_of_three_values() -> None:
    with pytest.raises(ValidationError):
        AgentAnswer(scope="advice")  # type: ignore[arg-type]
    assert AgentAnswer(scope="outside_reports").answer == []


def test_every_field_is_described_for_the_model() -> None:
    schema = AgentAnswer.model_json_schema()
    sentence = schema["$defs"]["AgentSentence"]["properties"]
    assert all("description" in field for field in sentence.values())
    assert "description" in schema["properties"]["scope"]
