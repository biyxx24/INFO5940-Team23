"""The answer schema as a provider receives it (BR-U2-65, peer review UC-3).

The tests look at the complete ``AgentAnswer`` schema, with every nested part, because a
provider that enforces a schema strictly refuses it as a whole when one part breaks a rule.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from langchain.agents import create_agent
from langchain.agents.structured_output import ProviderStrategy, StructuredOutputValidationError
from langchain_core.messages import AIMessage
from openai.lib._pydantic import to_strict_json_schema
from pydantic import ValidationError

from reporttrace.agent.answer_schema import (
    AgentAnswer,
    AgentComparisonCell,
    AgentComparisonRow,
    AgentFigure,
    AgentGap,
    AgentQuote,
    AgentSentence,
)
from tests.fakes.answers import make_answer, make_figure
from tests.fakes.fake_model import scripted_model

PARTS = [
    AgentSentence,
    AgentFigure,
    AgentQuote,
    AgentComparisonCell,
    AgentComparisonRow,
    AgentGap,
    AgentAnswer,
]
# Keywords that strict structured output does not accept on every provider.
UNSUPPORTED = {"default", "minLength", "maxLength", "minItems", "maxItems", "pattern", "format"}


def _sentence() -> AgentSentence:
    return AgentSentence(text="Revenue grew.", citations=["CALC-001"], topic="revenue growth")


def _full_answer() -> AgentAnswer:
    """An answer that uses every part of the schema, with an empty cell and a null field."""
    return AgentAnswer(
        scope="answered",
        answer=[_sentence(), _sentence()],
        figures=[
            AgentFigure(label="Revenue growth", source_id="CALC-001", quoted_text=None),
            AgentFigure(
                label="Services", source_id="AAPL-FY2025-ITEM7-0000", quoted_text="$104.2 billion"
            ),
        ],
        quotes=[
            AgentQuote(
                text="driven by higher net sales", evidence_id="AAPL-FY2025-ITEM7-0000", topic="t"
            )
        ],
        comparison=[
            AgentComparisonRow(
                aspect="sales drivers",
                status="only_some_years",
                cells=[
                    AgentComparisonCell(fiscal_year=2024, sentences=[]),
                    AgentComparisonCell(fiscal_year=2025, sentences=[_sentence()]),
                ],
            )
        ],
        not_found=[AgentGap(topic="the outlook")],
        suggestions=["What drove Services growth?"],
    )


def _objects(node: Any, path: str = "$") -> list[tuple[str, dict[str, Any]]]:
    found: list[tuple[str, dict[str, Any]]] = []
    if isinstance(node, dict):
        if "properties" in node:
            found.append((path, node))
        for key, value in node.items():
            found.extend(_objects(value, f"{path}.{key}"))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            found.extend(_objects(value, f"{path}[{index}]"))
    return found


def _keywords(node: Any, parent: str = "") -> set[str]:
    """Every schema keyword in use; the names of fields and of parts are not keywords."""
    names = parent in ("properties", "$defs")
    found: set[str] = set()
    if isinstance(node, dict):
        for key, value in node.items():
            if not names:
                found.add(key)
            found |= _keywords(value, "" if names else key)
    elif isinstance(node, list):
        for value in node:
            found |= _keywords(value)
    return found


# --- the schema that the provider gets ------------------------------------------------------


def test_every_object_requires_all_its_fields_and_accepts_no_others() -> None:
    schema = AgentAnswer.model_json_schema()
    objects = _objects(schema)
    assert len(objects) == len(PARTS)  # the answer and its six nested parts
    for path, node in objects:
        assert sorted(node["required"]) == sorted(node["properties"]), path
        assert node["additionalProperties"] is False, path


def test_the_schema_has_no_defaults_and_no_length_keywords() -> None:
    keywords = _keywords(AgentAnswer.model_json_schema())
    assert {"properties", "required", "additionalProperties", "description"} <= keywords
    assert keywords & UNSUPPORTED == set()


def test_the_schema_is_already_in_the_strict_form() -> None:
    # The converter of the OpenAI library rewrites a schema into the strict form. It has
    # nothing to change here.
    assert to_strict_json_schema(AgentAnswer) == AgentAnswer.model_json_schema()


def test_langchain_sends_the_schema_unchanged_and_marked_strict() -> None:
    sent = ProviderStrategy(AgentAnswer, strict=True).to_model_kwargs()["response_format"]
    assert sent["type"] == "json_schema"
    assert sent["json_schema"]["strict"] is True
    assert sent["json_schema"]["name"] == "AgentAnswer"
    assert sent["json_schema"]["schema"] == AgentAnswer.model_json_schema()


def test_quoted_text_is_required_and_may_be_null() -> None:
    figure = AgentAnswer.model_json_schema()["$defs"]["AgentFigure"]
    assert "quoted_text" in figure["required"]
    assert {option.get("type") for option in figure["properties"]["quoted_text"]["anyOf"]} == {
        "string",
        "null",
    }
    assert make_figure("Growth", "CALC-001").quoted_text is None
    with pytest.raises(ValidationError):
        AgentFigure(label="Growth", source_id="CALC-001")  # type: ignore[call-arg]


def test_every_field_is_described_for_the_model() -> None:
    schema = AgentAnswer.model_json_schema()
    for path, node in _objects(schema):
        for name, field in node["properties"].items():
            assert field.get("description"), f"{path}.{name}"


def test_the_descriptions_name_the_limits_that_the_check_enforces() -> None:
    # The schema carries no length keywords; tests/unit/agent/test_checking_review.py shows
    # that the answer check enforces these limits.
    fields = AgentAnswer.model_fields
    assert "Two to five sentences" in str(fields["answer"].description)
    assert "At most three" in str(fields["suggestions"].description)
    assert "At least one ID" in str(AgentSentence.model_fields["citations"].description)
    assert "at most 600 characters" in str(AgentSentence.model_fields["text"].description)


# --- what the model may and may not return --------------------------------------------------


def test_a_complete_answer_survives_a_round_trip_through_json() -> None:
    answer = _full_answer()
    data = json.loads(answer.model_dump_json())
    assert data["figures"][0]["quoted_text"] is None
    assert data["comparison"][0]["cells"][0] == {"fiscal_year": 2024, "sentences": []}
    assert AgentAnswer.model_validate(data) == answer


@pytest.mark.parametrize("part", PARTS)
def test_a_missing_field_is_refused_in_every_part(part: type) -> None:
    whole = json.loads(_full_answer().model_dump_json())
    examples: dict[type, dict[str, Any]] = {
        AgentAnswer: whole,
        AgentSentence: whole["answer"][0],
        AgentFigure: whole["figures"][0],
        AgentQuote: whole["quotes"][0],
        AgentComparisonRow: whole["comparison"][0],
        AgentComparisonCell: whole["comparison"][0]["cells"][0],
        AgentGap: whole["not_found"][0],
    }
    example = examples[part]
    part.model_validate(example)  # type: ignore[attr-defined]
    for name in example:
        cut = {key: value for key, value in example.items() if key != name}
        with pytest.raises(ValidationError):
            part.model_validate(cut)  # type: ignore[attr-defined]


@pytest.mark.parametrize("part", PARTS)
def test_an_extra_field_is_refused_in_every_part(part: type) -> None:
    whole = json.loads(_full_answer().model_dump_json())
    examples: dict[type, dict[str, Any]] = {
        AgentAnswer: whole,
        AgentSentence: whole["answer"][0],
        AgentFigure: whole["figures"][0],
        AgentQuote: whole["quotes"][0],
        AgentComparisonRow: whole["comparison"][0],
        AgentComparisonCell: whole["comparison"][0]["cells"][0],
        AgentGap: whole["not_found"][0],
    }
    with pytest.raises(ValidationError):
        part.model_validate({**examples[part], "confidence": 0.9})  # type: ignore[attr-defined]


def test_scope_is_one_of_three_values() -> None:
    whole = json.loads(_full_answer().model_dump_json())
    with pytest.raises(ValidationError):
        AgentAnswer.model_validate({**whole, "scope": "advice"})
    # Changed by UC-3: every list is given; an answer outside the reports has empty lists.
    assert make_answer("outside_reports").answer == []
    with pytest.raises(ValidationError):
        AgentAnswer(scope="outside_reports")  # type: ignore[call-arg]


def test_status_is_one_of_three_values() -> None:
    row = json.loads(_full_answer().model_dump_json())["comparison"][0]
    for status in ("changed", "same", "only_some_years"):
        assert AgentComparisonRow.model_validate({**row, "status": status}).status == status
    with pytest.raises(ValidationError):
        AgentComparisonRow.model_validate({**row, "status": "incomplete"})


def test_limits_are_left_to_the_answer_check() -> None:
    # Changed by UC-3: the schema no longer refuses these; the answer check removes them
    # (no_valid_citation, too_many_sentences), so one long answer does not fail a whole run.
    sentence = AgentSentence(text="Revenue grew.", citations=[], topic="revenue growth")
    assert sentence.citations == []
    assert len(make_answer(answer=[_sentence()] * 6).answer) == 6


# --- through LangChain, with the scripted model ---------------------------------------------


def _run(payload: dict[str, Any]) -> Any:
    model = scripted_model([AIMessage(content=json.dumps(payload))])
    agent = create_agent(
        model, tools=[], response_format=ProviderStrategy(AgentAnswer, strict=True)
    )
    return agent.invoke({"messages": [{"role": "user", "content": "What changed?"}]})


def test_the_agent_returns_a_complete_answer_as_agent_answer() -> None:
    answer = _full_answer()
    result = _run(json.loads(answer.model_dump_json()))
    assert result["structured_response"] == answer


@pytest.mark.parametrize("change", ["missing", "extra"])
def test_the_agent_refuses_an_answer_that_breaks_the_schema(change: str) -> None:
    payload = json.loads(_full_answer().model_dump_json())
    if change == "missing":
        del payload["comparison"][0]["cells"][0]["sentences"]
    else:
        payload["figures"][0]["confidence"] = 0.9
    with pytest.raises(StructuredOutputValidationError):
        _run(payload)
