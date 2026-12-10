"""Guard the read-only graph comparison against hiding business differences."""

import copy
from app.product.graph_verifier import normalized


def graph():
    return {"target": "financial", "version": "i1-financial-v1", "vertices": [{
        "id": "unit", "label": "KnowledgeUnit", "properties": {"content": {
            "statement": "canonical fact", "dependencies": [{"knowledge_id": "K1", "role": "required",
                                                                "statement": "duplicated fact"}]}}}],
            "edges": [{"id": "edge", "source": "unit", "target": "other", "properties": {"role": "required"}}]}


def test_normalization_only_removes_embedded_copies():
    original = graph()
    another = copy.deepcopy(original)
    del another["vertices"][0]["properties"]["content"]["dependencies"][0]["statement"]
    assert normalized(original) == normalized(another)
    another["vertices"][0]["properties"]["content"]["statement"] = "different fact"
    assert normalized(original) != normalized(another)
    another = copy.deepcopy(original)
    another["edges"][0]["properties"]["role"] = "different role"
    assert normalized(original) != normalized(another)
