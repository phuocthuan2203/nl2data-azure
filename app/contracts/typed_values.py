"""Lossless JSON representation for supported SQL values and nested structures."""

import math
from datetime import date, datetime
from decimal import Decimal
from typing import Any


def encode_value(value: Any) -> dict:
    if value is None:
        return {"type": "null", "value": None}
    if isinstance(value, bool):
        return {"type": "bool", "value": value}
    if isinstance(value, int):
        return {"type": "int", "value": str(value)}
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("non-finite floats are unsupported")
        return {"type": "float", "value": value}
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("non-finite decimals are unsupported")
        return {"type": "decimal", "value": str(value)}
    if isinstance(value, datetime):
        return {"type": "timestamp", "value": value.isoformat()}
    if isinstance(value, date):
        return {"type": "date", "value": value.isoformat()}
    if isinstance(value, str):
        return {"type": "text", "value": value}
    if isinstance(value, (list, tuple)):
        return {"type": "array", "value": [encode_value(v) for v in value]}
    if isinstance(value, dict) and all(isinstance(k, str) for k in value):
        return {"type": "object", "value": {k: encode_value(v) for k, v in value.items()}}
    raise TypeError(f"unsupported SQL value: {type(value).__name__}")


def decode_value(cell: dict) -> Any:
    if not isinstance(cell, dict) or set(cell) != {"type", "value"}:
        raise ValueError("invalid tagged SQL value")
    kind, value = cell["type"], cell["value"]
    try:
        if kind == "null" and value is None:
            return None
        if kind == "bool" and type(value) is bool:
            return value
        if kind == "int" and isinstance(value, str) and str(int(value)) == value:
            return int(value)
        if kind == "float" and type(value) in (float, int) and math.isfinite(value):
            return float(value)
        if kind == "decimal" and isinstance(value, str) and Decimal(value).is_finite():
            return Decimal(value)
        if kind == "timestamp" and isinstance(value, str):
            return datetime.fromisoformat(value)
        if kind == "date" and isinstance(value, str):
            return date.fromisoformat(value)
        if kind == "text" and isinstance(value, str):
            return value
        if kind == "array" and isinstance(value, list):
            return [decode_value(v) for v in value]
        if kind == "object" and isinstance(value, dict) and all(isinstance(k, str) for k in value):
            return {k: decode_value(v) for k, v in value.items()}
    except (ValueError, ArithmeticError) as exc:
        raise ValueError("invalid tagged SQL value") from exc
    raise ValueError("invalid tagged SQL value")
