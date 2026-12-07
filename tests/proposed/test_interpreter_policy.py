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
                        "missing referents", "different plausible meanings", "knowledge retrieval"):
        assert instruction in text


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
