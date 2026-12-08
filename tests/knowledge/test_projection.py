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
            if "statement" in dependency:
                assert dependency["statement"] == original["validated_statement"]
            else:
                assert dependency["reference"] == "previously_included_prerequisite"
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


def test_document_contains_transitive_prerequisite_and_scope():
    docs = {doc['id']: json.loads(doc['content']) for doc in project()}
    direct = docs['K060']['dependencies']
    assert direct[0]['knowledge_id'] == 'K012'
    nested = direct[0]['dependencies']
    assert nested[0]['knowledge_id'] == 'K002'
    assert nested[0]['physical_grounding'] == docs['K002']['physical_grounding']
    assert nested[0]['scope'] == docs['K002']['scope']


def test_all_document_closures_keep_every_fact_mapping_and_edge():
    rows = {row['knowledge_id']: row for row in
            (json.loads(line) for line in (CANONICAL / 'knowledge.jsonl').read_text().splitlines())}
    for doc in project():
        seen = set()
        def visit(parent_id, dependencies):
            assert {dep['knowledge_id'] for dep in dependencies} == set(rows[parent_id]['knowledge_dependencies'])
            for dep in dependencies:
                key = dep['knowledge_id']
                assert dep['role'] == rows[parent_id]['dependency_roles'][key]
                if 'reference' in dep:
                    assert key in seen
                    continue
                assert dep['statement'] == rows[key]['validated_statement']
                assert dep['physical_grounding'] == rows[key]['physical_grounding']
                assert dep['scope'] == rows[key]['applicable_conditions_and_scope']
                assert dep['usage_conditions'] == rows[key]['usage_conditions']
                seen.add(key)
                visit(key, dep.get('dependencies', []))
        visit(doc['id'], json.loads(doc['content'])['dependencies'])
