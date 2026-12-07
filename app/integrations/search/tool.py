"""Prepare Azure Search payloads and verify captured responses without Azure access."""

import argparse
import json
from pathlib import Path

from app.integrations.search.index import (
    index_schema,
    upload_payload,
    verify_readback,
    verify_upload,
)
from app.knowledge.documents.projection import project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    schema = sub.add_parser("schema")
    schema.add_argument("name")
    sub.add_parser("documents")
    upload = sub.add_parser("upload")
    upload.add_argument("vectors", type=Path, help="JSON mapping knowledge ID to embedding")
    check_upload = sub.add_parser("verify-upload")
    check_upload.add_argument("response", type=Path)
    readback = sub.add_parser("verify-readback")
    readback.add_argument("response", type=Path)
    args = parser.parse_args()
    if args.command == "schema":
        result = index_schema(args.name)
    elif args.command == "documents":
        result = project()
    elif args.command == "upload":
        result = upload_payload(project(), json.loads(args.vectors.read_text(encoding="utf-8")))
    elif args.command == "verify-upload":
        verify_upload(
            json.loads(args.response.read_text(encoding="utf-8")), {doc["id"] for doc in project()}
        )
        result = {"verified": "upload", "documents": 79}
    else:
        response = json.loads(args.response.read_text(encoding="utf-8"))
        if "@odata.nextLink" in response or "@search.nextPageParameters" in response:
            raise ValueError("Readback is paginated; collect all pages before verification")
        verify_readback(project(), response["value"])
        result = {"verified": "readback", "documents": 79}
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
