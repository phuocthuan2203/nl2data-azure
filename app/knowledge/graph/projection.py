"""Deterministic graph projection of the approved Financial release."""

import hashlib
import json
from pathlib import Path

from app.knowledge.documents.projection import CANONICAL, RELEASE, ROOT, project as documents


def project(release_dir: Path = CANONICAL, schema_path: Path | None = None) -> dict:
    """Build scoped vertices and directed edges after validating canonical assets."""
    docs = {doc["id"]: doc for doc in documents(release_dir, schema_path)}
    manifest = json.loads((release_dir / "manifest.json").read_text(encoding="utf-8"))
    schema = json.loads((schema_path or ROOT / manifest["evidence"]["schema_path"]).read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in (release_dir / "knowledge.jsonl").read_text(encoding="utf-8").splitlines()]
    prefix = f"financial:{RELEASE}"
    vertices, edges = [], []

    def vertex(label, key, properties):
        identifier = f"{prefix}:{label}:{key}"
        vertices.append({"id": identifier, "label": label, "target": "financial", "version": RELEASE, "properties": properties})
        return identifier

    def edge(label, source, target, properties=None):
        properties = properties or {}
        identity = json.dumps([label, source, target, properties], sort_keys=True, separators=(",", ":"))
        edges.append({"id": hashlib.sha256(identity.encode()).hexdigest(), "label": label, "source": source, "target": target, "properties": properties})

    database = vertex("Database", "financial", {"dataset_id": manifest["dataset_id"], "snapshot": schema["snapshot"]})
    columns = {}
    for table in sorted(schema["tables"], key=lambda t: (t["schema"], t["name"])):
        table_name = f'{table["schema"]}.{table["name"]}'
        table_id = vertex("Table", table_name, {"schema": table["schema"], "name": table["name"], "constraints": table["constraints"], "row_count": table["row_count"]})
        edge("HAS_TABLE", database, table_id)
        for column in table["columns"]:
            name = f'{table_name}.{column["column_name"]}'
            columns[name] = vertex("Column", name, column)
            edge("HAS_COLUMN", table_id, columns[name])
    for table in schema["tables"]:
        for constraint in table["constraints"]:
            if constraint["constraint_type"] != "FOREIGN KEY":
                continue
            child, parent = constraint["columns"], constraint["referenced_columns"]
            if len(child) != len(parent) or not child:
                raise ValueError("Invalid foreign key components")
            for position, (left, right) in enumerate(zip(child, parent), 1):
                source = f'{table["schema"]}.{table["name"]}.{left}'
                target = f'{constraint["referenced_schema"]}.{constraint["referenced_table"]}.{right}'
                edge("REFERENCES", columns[source], columns[target], {"constraint": constraint, "position": position})
    knowledge = {}
    for row in sorted(rows, key=lambda r: r["knowledge_id"]):
        key = row["knowledge_id"]
        doc = docs[key]
        knowledge[key] = vertex("KnowledgeUnit", key, {"knowledge_id": key, "content": json.loads(doc["content"]), "provenance": json.loads(doc["provenance"])})
    for row in sorted(rows, key=lambda r: r["knowledge_id"]):
        source = knowledge[row["knowledge_id"]]
        for name, mapping in sorted(row["physical_grounding"]["columns"].items()):
            edge("USES_COLUMN", source, columns[name], {"mapping": mapping})
        for dep in sorted(row["knowledge_dependencies"]):
            edge("DEPENDS_ON", source, knowledge[dep], {"role": row["dependency_roles"][dep]})
    vertices.sort(key=lambda v: v["id"])
    edges.sort(key=lambda e: e["id"])
    if len({v["id"] for v in vertices}) != len(vertices) or len({e["id"] for e in edges}) != len(edges):
        raise ValueError("Duplicate graph identity")
    return {"target": "financial", "version": RELEASE, "vertices": vertices, "edges": edges}
