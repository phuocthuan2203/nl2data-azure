"""Read only integrity-pinned, displayable canonical business knowledge."""

import hashlib
import json
import re
from functools import lru_cache

from app.knowledge.documents.projection import CANONICAL, DATASET, MANIFEST_SHA256, RELEASE


@lru_cache(maxsize=1)
def public_knowledge():
    """Return safe fields only; an unavailable or altered release fails closed."""
    try:
        manifest_bytes = (CANONICAL / 'manifest.json').read_bytes()
        if hashlib.sha256(manifest_bytes).hexdigest() != MANIFEST_SHA256:
            return {}
        manifest = json.loads(manifest_bytes)
        if (manifest.get('version'), manifest.get('dataset_id'), manifest['approval']['status']) != (
            RELEASE, DATASET, 'APPROVED_CANONICAL_SOURCE'
        ):
            return {}
        raw = (CANONICAL / 'knowledge.jsonl').read_bytes()
        metadata = manifest['files']['knowledge.jsonl']
        if hashlib.sha256(raw).hexdigest() != metadata['sha256']:
            return {}
        rows = [json.loads(line) for line in raw.splitlines()]
        if len(rows) != metadata['records'] or len({row['knowledge_id'] for row in rows}) != len(rows):
            return {}
        result = {}
        for row in rows:
            key, statement = row['knowledge_id'], row['validated_statement']
            category = row['knowledge_classification']
            if not isinstance(key, str) or not isinstance(statement, str) or not isinstance(category, str):
                continue
            # The approved business release includes snapshot-level business rules;
            # private benchmark references and potentially identifying values stay excluded.
            if ('snapshot' in category.casefold() or
                    re.search(r'\b[0-9]{5,}\b|@|https?://|\b(?:benchmark|bird|question|evidence)\b', statement, re.IGNORECASE)):
                continue
            lower = statement.casefold()
            topics = (('account', 'Accounts'), ('client', 'Customers'), ('customer', 'Customers'),
                      ('transaction', 'Transactions'), ('loan', 'Loans'), ('card', 'Cards'),
                      ('district', 'Districts'), ('payment', 'Payments'))
            topic = next((label for word, label in topics if word in lower), None)
            title = f'{topic} — business knowledge' if topic else f'Business knowledge {key}'
            result[key] = {'id': key, 'title': title,
                           'statement': statement, 'source': 'Approved Financial business knowledge',
                           'source_version': RELEASE}
        return result
    except (OSError, ValueError, KeyError, TypeError):
        return {}
