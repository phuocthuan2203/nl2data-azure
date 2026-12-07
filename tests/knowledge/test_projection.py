import json
from pathlib import Path

import pytest

from app.knowledge.documents.projection import CANONICAL, project


def test_projection_covers_canonical_units_and_content():
    rows = [json.loads(line) for line in (CANONICAL / "knowledge.jsonl").read_text().splitlines()]
    documents = project()
    assert documents == project()
    assert len(documents) == len(rows) == 79
    expected = {row["knowledge_id"]: row for row in rows}
    assert {doc["id"] for doc in documents} == expected.keys()
    assert sum(row["usage_conditions"]["query_generation_allowed"] for row in rows) == 76
    for doc in documents:
        row = expected[doc["id"]]
        content = json.loads(doc["content"])
        for key, source in (
            ("statement", "validated_statement"),
            ("physical_grounding", "physical_grounding"),
            ("scope", "applicable_conditions_and_scope"),
            ("permitted_usage", "permitted_usage"),
            ("usage_conditions", "usage_conditions"),
        ):
            assert content[key] == row[source]
        assert doc["dependency_ids"] == row["knowledge_dependencies"]
        for dependency in content["dependencies"]:
            original = expected[dependency["knowledge_id"]]
            assert dependency["statement"] == original["validated_statement"]
            assert dependency["role"] == row["dependency_roles"][dependency["knowledge_id"]]
        assert (
            json.loads(doc["provenance"])["authoritative_provenance"]
            == row["authoritative_provenance"]
        )


def test_rejects_corrupted_release(tmp_path: Path):
    for path in CANONICAL.iterdir():
        (tmp_path / path.name).write_bytes(path.read_bytes())
    with (tmp_path / "knowledge.jsonl").open("ab") as file:
        file.write(b"corruption")
    with pytest.raises(ValueError, match="hash mismatch"):
        project(tmp_path)
