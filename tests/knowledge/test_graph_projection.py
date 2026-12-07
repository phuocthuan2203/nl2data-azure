import json
from collections import Counter

from app.knowledge.documents.projection import project as documents
from app.knowledge.graph.projection import project


def test_graph_counts_endpoints_and_projection_equivalence():
    graph = project()
    assert graph == project()
    vertices = {v["id"]: v for v in graph["vertices"]}
    assert Counter(v["label"] for v in vertices.values()) == {"Database": 1, "Table": 8, "Column": 55, "KnowledgeUnit": 79}
    assert Counter(e["label"] for e in graph["edges"]) == {"HAS_TABLE": 8, "HAS_COLUMN": 55, "REFERENCES": 8, "USES_COLUMN": 251, "DEPENDS_ON": 93}
    endpoint_labels = {"HAS_TABLE": ("Database", "Table"), "HAS_COLUMN": ("Table", "Column"), "REFERENCES": ("Column", "Column"), "USES_COLUMN": ("KnowledgeUnit", "Column"), "DEPENDS_ON": ("KnowledgeUnit", "KnowledgeUnit")}
    for edge in graph["edges"]:
        assert (vertices[edge["source"]]["label"], vertices[edge["target"]]["label"]) == endpoint_labels[edge["label"]]
    by_id = {v["properties"]["knowledge_id"]: v for v in vertices.values() if v["label"] == "KnowledgeUnit"}
    for doc in documents():
        node = by_id[doc["id"]]
        assert node["target"] == doc["target"] and node["version"] == doc["knowledge_version"]
        assert node["properties"]["content"] == json.loads(doc["content"])
        assert node["properties"]["provenance"] == json.loads(doc["provenance"])
        outgoing = [e for e in graph["edges"] if e["source"] == node["id"]]
        mappings = {vertices[e["target"]]["id"].split(":Column:")[1]: e["properties"]["mapping"] for e in outgoing if e["label"] == "USES_COLUMN"}
        assert mappings == node["properties"]["content"]["physical_grounding"]["columns"]
        dependencies = {vertices[e["target"]]["properties"]["knowledge_id"]: e["properties"]["role"] for e in outgoing if e["label"] == "DEPENDS_ON"}
        assert dependencies == {d["knowledge_id"]: d["role"] for d in node["properties"]["content"]["dependencies"]}


def test_foreign_keys_preserve_direction_and_constraint_components():
    graph = project()
    vertices = {v["id"]: v for v in graph["vertices"]}
    for edge in graph["edges"]:
        if edge["label"] != "REFERENCES":
            continue
        constraint = edge["properties"]["constraint"]
        position = edge["properties"]["position"] - 1
        child = vertices[edge["source"]]["properties"]
        parent = vertices[edge["target"]]["properties"]
        assert (child["schema_name"], child["table_name"], child["column_name"]) == (
            constraint["schema_name"], constraint["table_name"], constraint["columns"][position]
        )
        assert (parent["schema_name"], parent["table_name"], parent["column_name"]) == (
            constraint["referenced_schema"], constraint["referenced_table"], constraint["referenced_columns"][position]
        )


def test_canonical_release_matches_graph_independently():
    from app.knowledge.documents.projection import CANONICAL

    graph = project()
    vertices = {vertex["id"]: vertex for vertex in graph["vertices"]}
    nodes = {vertex["properties"]["knowledge_id"]: vertex for vertex in graph["vertices"] if vertex["label"] == "KnowledgeUnit"}
    rows = [json.loads(line) for line in (CANONICAL / "knowledge.jsonl").read_text(encoding="utf-8").splitlines()]
    assert set(nodes) == {row["knowledge_id"] for row in rows}
    for row in rows:
        node = nodes[row["knowledge_id"]]
        content = node["properties"]["content"]
        for projected, original in (("statement", "validated_statement"), ("classification", "knowledge_classification"), ("physical_grounding", "physical_grounding"), ("scope", "applicable_conditions_and_scope"), ("permitted_usage", "permitted_usage"), ("usage_conditions", "usage_conditions")):
            assert content[projected] == row[original]
        assert node["properties"]["provenance"]["authoritative_provenance"] == row["authoritative_provenance"]
        dependencies = {vertices[e["target"]]["properties"]["knowledge_id"]: e["properties"]["role"] for e in graph["edges"] if e["label"] == "DEPENDS_ON" and e["source"] == node["id"]}
        assert dependencies == row["dependency_roles"]
        mappings = {e["target"].split(":Column:")[1]: e["properties"]["mapping"] for e in graph["edges"] if e["label"] == "USES_COLUMN" and e["source"] == node["id"]}
        assert mappings == row["physical_grounding"]["columns"]
