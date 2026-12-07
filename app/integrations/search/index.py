"""Index schema and validated offline ingestion/readback payloads."""

from app.integrations.search.adapter import DIMENSIONS, MODEL, validate_vector


def index_schema(name: str, dimensions: int = DIMENSIONS) -> dict:
    if not name or dimensions < 1:
        raise ValueError("Invalid index configuration")
    return {
        "name": name,
        "fields": [
            {"name": "id", "type": "Edm.String", "key": True, "filterable": True},
            {"name": "target", "type": "Edm.String", "filterable": True},
            {"name": "knowledge_version", "type": "Edm.String", "filterable": True},
            {"name": "embedding_model", "type": "Edm.String", "filterable": True},
            {
                "name": "content",
                "type": "Edm.String",
                "searchable": True,
                "analyzer": "en.microsoft",
            },
            {"name": "classification", "type": "Edm.String", "searchable": True},
            {"name": "dependency_ids", "type": "Collection(Edm.String)", "filterable": True},
            {"name": "provenance", "type": "Edm.String"},
            {
                "name": "embedding",
                "type": "Collection(Edm.Single)",
                "searchable": True,
                "retrievable": False,
                "dimensions": dimensions,
                "vectorSearchProfile": "knowledge-vector",
            },
        ],
        "vectorSearch": {
            "algorithms": [
                {"name": "knowledge-hnsw", "kind": "hnsw", "hnswParameters": {"metric": "cosine"}}
            ],
            "profiles": [{"name": "knowledge-vector", "algorithm": "knowledge-hnsw"}],
        },
    }


def upload_payload(
    documents: list[dict],
    vectors: dict[str, list],
    dimensions: int = DIMENSIONS,
    model: str = MODEL,
) -> dict:
    ids = [doc["id"] for doc in documents]
    if not model or len(set(ids)) != len(ids) or set(ids) != set(vectors):
        raise ValueError("Vectors must correspond exactly to unique document IDs")
    return {
        "value": [
            {
                "@search.action": "upload",
                **doc,
                "embedding_model": model,
                "embedding": validate_vector(vectors[doc["id"]], dimensions),
            }
            for doc in documents
        ]
    }


def verify_upload(response: dict, expected_ids: set[str]) -> None:
    rows = response.get("value")
    if not isinstance(rows, list) or len(rows) != len(expected_ids):
        raise ValueError("Incomplete upload response")
    if {r.get("key") for r in rows} != expected_ids or any(
        r.get("status") is not True for r in rows
    ):
        raise ValueError("Upload failed or returned unexpected IDs")


def verify_readback(documents: list[dict], rows: list[dict], model: str = MODEL) -> None:
    expected = {doc["id"]: doc for doc in documents}
    if len(rows) != len(expected) or {row.get("id") for row in rows} != set(expected):
        raise ValueError("Readback IDs differ from projection")
    for row in rows:
        original = expected[row["id"]]
        if row.get("embedding_model") != model or any(
            row.get(key) != value for key, value in original.items()
        ):
            raise ValueError(f"Readback mismatch: {row['id']}")


async def embed_documents(
    documents, embedder, run_id, model: str = MODEL, dimensions: int = DIMENSIONS
):
    """Use the WP-00 embedder contract; return vectors and its usage evidence."""
    from app.contracts.models import EmbeddingRequest

    ids = [doc["id"] for doc in documents]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Expected distinct documents")
    response = await embedder.embed(
        EmbeddingRequest(
            run_id=run_id, texts=tuple(doc["content"] for doc in documents), model_version=model
        )
    )
    if len(response.vectors) != len(documents):
        raise ValueError("Embedder returned an unexpected vector count")
    return {
        key: validate_vector(vector, dimensions)
        for key, vector in zip(ids, response.vectors, strict=True)
    }, response.usage
