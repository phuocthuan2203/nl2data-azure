"""Verify prompt and structured boundary, not live model decision quality."""
import asyncio
import json
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.engines.proposed.agents import make_agents
from app.engines.proposed.models import IntentAssessment


def test_prompt_encodes_general_clarification_policy():
    text = Path("prompts/proposed/interpreter.txt").read_text()
    for instruction in ("entire applicable data scope", "optional restrictions are unspecified",
                        "preserve every restriction", "original question and confirmed clarifications",
                        "missing referents", "different plausible meanings", "concrete knowledge needs",
                        "explicitly distinguishes the relevant alternatives", "denominator",
                        "excluded from a comparison set", "available evidence establishes",
                        "availability is uncertain rather than established"):
        assert instruction in text


def test_prompt_addresses_undefined_business_thresholds():
    text = Path("prompts/proposed/interpreter.txt").read_text()
    assert "Do not invent a threshold" in text
    assert "retrieval may provide an authoritative definition" in text
    assert "ask for the cutoff in business terms" in text
    assert "do not suggest arbitrary numeric examples" in text


@pytest.mark.parametrize(("question", "decision", "need"), [
    ("How many books exist?", "PROCEED", "book definition"),
    ("What is the sum of distances?", "PROCEED", "distance definition"),
    ("Count books published in 2020", "PROCEED", "publication date"),
    ("How many of those?", "CLARIFY", "missing referent"),
    ("What is the average rate?", "CLARIFY", "metric ambiguity"),
    ("Count overdue parcels", "PROCEED", "overdue definition"),
])
def test_structured_input_and_output_contract(question, decision, need):
    class Model:
        async def invoke_typed(self, request, output_type):
            self.request = request
            return IntentAssessment(decision=decision, intent=question, knowledge_needs=(need,),
                                    reason="synthetic decision"), None
    model = Model()
    interpreter, _ = make_agents(model, uuid4())
    history = [{"clarification": "Which collection?", "reply": "The archive"}]
    result = asyncio.run(interpreter.run({"question": question, "history": history}))
    assert result.decision == decision and result.knowledge_needs == (need,)
    assert question in model.request.content and json.dumps(history[0])[1:-1] in model.request.content
    assert "entire applicable data scope" in model.request.content


def test_invalid_structured_output_is_rejected():
    with pytest.raises(ValidationError):
        IntentAssessment.model_validate({"decision": "MAYBE", "intent": "x", "knowledge_needs": [], "reason": "x"})


@pytest.mark.parametrize("changes", [
    {"reason": "   "}, {"intent": "\n"}, {"knowledge_needs": ["  "]},
])
def test_blank_interpretation_fields_are_rejected(changes):
    data = {"decision": "CLARIFY", "intent": "count accounts",
            "knowledge_needs": [], "reason": "Which period?"}
    data.update(changes)
    with pytest.raises(ValidationError):
        IntentAssessment.model_validate(data)


def test_policy_keeps_supported_part_and_accepts_open_ended_replies():
    prompt = Path("prompts/proposed/interpreter.txt").read_text()
    assert "do not refuse the supported part or silently drop the unsupported part" in prompt
    assert "If they agree, proceed with that part and retain its original constraints" in prompt
    assert "If it does not resolve the material choice" in prompt
    assert "allow the user to specify another intended meaning" in prompt


def test_scripted_continuation_passes_original_question_and_complete_history():
    class Model:
        async def invoke_typed(self, request, output_type):
            self.request = request
            return IntentAssessment(
                decision="PROCEED",
                intent="Compare eligible members with other members at their branch",
                knowledge_needs=("Member branch relationship",),
                reason="The comparison set was confirmed",
            ), None

    model = Model()
    interpreter, _ = make_agents(model, uuid4())
    question = "Compare members with more than five borrowings with their branch peers, excluding themselves."
    history = [{"clarification": "Include members with no borrowings?", "reply": "Yes"}]
    result = asyncio.run(interpreter.run({"question": question, "history": history}))
    assert result.decision == "PROCEED"
    assert question in model.request.content
    assert json.dumps(history[0])[1:-1] in model.request.content
    assert "excluded from a comparison set" in model.request.content


def test_cross_engine_probe_catalog_is_self_contained():
    probes = json.loads(Path("tests/proposed/classification-probes.json").read_text())
    assert len({probe["id"] for probe in probes}) == len(probes)
    assert {probe["expected_initial"] for probe in probes} == {"ANSWER", "CLARIFY", "REFUSE"}
    assert all(probe["setup"] and probe["question"] and probe["check"] for probe in probes)
    assert all(probe["expected_initial"] == "CLARIFY" and probe["continuation"]["reply"]
               and probe["continuation"]["check"] for probe in probes if "continuation" in probe)
