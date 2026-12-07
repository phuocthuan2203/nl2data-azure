"""Deterministic projection of the approved Financial knowledge release."""

import hashlib
import json
from pathlib import Path

RELEASE = "i1-financial-v1"
DATASET = "bird_minidev_financial"
MANIFEST_SHA256 = "e8b3a10aa3356d59a2da5f11c333c2e4ad05a8e7b321eed1094ef336a23cf380"
ROOT = Path(__file__).resolve().parents[3]
CANONICAL = ROOT / "data/financial/knowledge/canonical" / RELEASE


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def project(release_dir: Path = CANONICAL, schema_path: Path | None = None) -> list[dict]:
    """Validate the release and return one self-contained business document per unit."""
    manifest_bytes = (release_dir / "manifest.json").read_bytes()
    if hashlib.sha256(manifest_bytes).hexdigest() != MANIFEST_SHA256:
        raise ValueError("Canonical manifest hash mismatch")
    manifest = json.loads(manifest_bytes)
    if (manifest["version"], manifest["dataset_id"], manifest["approval"]["status"]) != (
        RELEASE,
        DATASET,
        "APPROVED_CANONICAL_SOURCE",
    ):
        raise ValueError("Unexpected canonical release")
    for name, metadata in manifest["files"].items():
        raw = (release_dir / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != metadata["sha256"]:
            raise ValueError(f"Canonical hash mismatch: {name}")
        if len(raw.splitlines()) != metadata["records"]:
            raise ValueError(f"Canonical record count mismatch: {name}")
    schema_path = schema_path or ROOT / manifest["evidence"]["schema_path"]
    if (
        hashlib.sha256(schema_path.read_bytes()).hexdigest()
        != manifest["evidence"]["schema_file_sha256"]
    ):
        raise ValueError("Physical schema hash mismatch")
    rows = [
        json.loads(line)
        for line in (release_dir / "knowledge.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    by_id = {row["knowledge_id"]: row for row in rows}
    if len(rows) != 79 or len(by_id) != 79:
        raise ValueError("Expected 79 distinct knowledge units")
    if sum(row["usage_conditions"]["query_generation_allowed"] is True for row in rows) != 76:
        raise ValueError("Expected 76 query-enabling units")
    documents = []
    for row in sorted(rows, key=lambda value: value["knowledge_id"]):
        dependencies = row["knowledge_dependencies"]
        if (
            set(dependencies) != set(row["dependency_roles"])
            or not set(dependencies) <= by_id.keys()
        ):
            raise ValueError(f"Invalid dependencies: {row['knowledge_id']}")
        # Include the prerequisite's approved content in the selected document itself;
        # this is a one-hop projection, not runtime graph traversal.
        prerequisite = [
            {
                "knowledge_id": dep,
                "role": row["dependency_roles"][dep],
                "statement": by_id[dep]["validated_statement"],
                "physical_grounding": by_id[dep]["physical_grounding"],
                "scope": by_id[dep]["applicable_conditions_and_scope"],
                "permitted_usage": by_id[dep]["permitted_usage"],
                "usage_conditions": by_id[dep]["usage_conditions"],
            }
            for dep in dependencies
        ]
        content = _json(
            {
                "statement": row["validated_statement"],
                "classification": row["knowledge_classification"],
                "physical_grounding": row["physical_grounding"],
                "scope": row["applicable_conditions_and_scope"],
                "permitted_usage": row["permitted_usage"],
                "usage_conditions": row["usage_conditions"],
                "dependencies": prerequisite,
            }
        )
        documents.append(
            {
                "id": row["knowledge_id"],
                "target": "financial",
                "knowledge_version": RELEASE,
                "content": content,
                "classification": row["knowledge_classification"],
                "dependency_ids": dependencies,
                "provenance": _json(
                    {
                        "canonical_release": RELEASE,
                        "canonical_file": "knowledge.jsonl",
                        "knowledge_id": row["knowledge_id"],
                        "authoritative_provenance": row["authoritative_provenance"],
                        "verification_evidence_references": row["verification_evidence_references"],
                        "verification_evidence_usage": row["verification_evidence_usage"],
                    }
                ),
            }
        )
    return documents
