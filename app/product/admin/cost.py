"""Estimate token consumption from persisted model evidence and explicit price versions."""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from app.contracts.models import TraceSpan, Usage


@dataclass(frozen=True, slots=True)
class Price:
    provider: str
    model: str
    deployment: str
    category: Literal["chat", "embedding"]
    currency: Literal["USD"]
    billing_unit_tokens: int
    input_rate: Decimal
    output_rate: Decimal | None
    cached_input_rate: Decimal | None
    source: str
    version: str
    effective_at: datetime
    region: str | None = None
    deployment_type: str | None = None
    pricing_set: str | None = None
    model_version: str | None = None
    verification_status: str | None = None
    verified_on: str | None = None
    reference_region: str | None = None
    meter_ids: tuple[str, ...] | None = None
    verification_note: str | None = None

    def __post_init__(self):
        if not all((self.provider, self.model, self.deployment, self.source, self.version)):
            raise ValueError("price identification and provenance are required")
        if self.effective_at.tzinfo is None or self.billing_unit_tokens <= 0:
            raise ValueError("timezone and positive billing unit required")
        if self.currency != "USD" or self.category not in ("chat", "embedding"):
            raise ValueError("unsupported price")
        for value in (self.input_rate, self.output_rate, self.cached_input_rate):
            if value is not None and (not isinstance(value, Decimal) or not value.is_finite() or value < 0):
                raise ValueError("rates must be nonnegative finite decimals")


@dataclass(frozen=True, slots=True)
class Estimate:
    completeness: Literal["complete", "partial", "unknown"]
    known_subtotal_usd: Decimal | None
    chat_usd: Decimal | None
    embedding_usd: Decimal | None
    unknown_attempts: int
    provenance: tuple[Price, ...]
    currency: str = "USD"


def estimate_run(run_id: UUID, spans: list[TraceSpan], usages: list[Usage],
                 prices: list[Price], *, evidence_complete: bool) -> Estimate:
    """Calculate known subtotal; caller attests that all run lifecycle segments were loaded.

    An empty evidence set is unknown. An unpriced or partially measured attempt is
    excluded entirely, rather than manufacturing a lower-bound component value.
    """
    if any(s.run_id != run_id for s in spans) or any(u.run_id != run_id for u in usages):
        raise ValueError("evidence belongs to another run")
    models = {s.span_id: s for s in spans if s.operation == "model.invoke"}
    unique: dict[UUID, Usage] = {}
    for usage in usages:
        previous = unique.get(usage.invocation_id)
        if previous is not None and previous != usage:
            raise ValueError("conflicting duplicate attempt")
        unique[usage.invocation_id] = usage
    counts = Counter(u.span_id for u in unique.values())
    unknown = sum(not counts[s.span_id] or s.status not in ("success", "error")
                  for s in models.values())
    if not models or not evidence_complete:
        unknown += 1
    subtotals = {"chat": Decimal(0), "embedding": Decimal(0)}
    priced = Counter()
    used: set[Price] = set()
    def model_matches(price, actual):
        return actual == price.model or (price.model_version is not None
                                          and actual == f"{price.model}-{price.model_version}")

    for usage in unique.values():
        if usage.status not in ("success", "error"):
            unknown += 1
            continue
        span = models.get(usage.span_id)
        kind = span.attributes.get("kind") if span else None
        candidates = [p for p in prices if span and model_matches(p, usage.model)
                      and p.deployment == usage.deployment and p.category == kind
                      and p.effective_at <= span.started_at]
        latest = max((p.effective_at for p in candidates), default=None)
        selected = [p for p in candidates if p.effective_at == latest]
        crossing = any(span and span.ended_at and model_matches(p, usage.model)
                       and p.deployment == usage.deployment and p.category == kind
                       and span.started_at < p.effective_at <= span.ended_at for p in prices)
        if len(selected) != 1 or kind not in subtotals or crossing:
            unknown += 1
            continue
        price = selected[0]
        inp, cached, out = usage.input_tokens, usage.cached_tokens, usage.output_tokens
        # Cached token absence is uncertain when a separate cache rate applies.
        if (inp is None or (cached is not None and cached > inp)
                or (price.cached_input_rate is not None and cached is None)
                or (kind == "chat" and cached is None)
                or (cached is not None and cached > 0 and price.cached_input_rate is None)
                or (kind == "chat" and (out is None or price.output_rate is None))):
            unknown += 1
            continue
        cached_count = cached or 0
        input_cost = ((inp - cached_count) * price.input_rate
                      + cached_count * (price.cached_input_rate if price.cached_input_rate is not None
                                        else price.input_rate))
        output_cost = out * price.output_rate if kind == "chat" else Decimal(0)
        subtotals[kind] += (input_cost + output_cost) / price.billing_unit_tokens
        priced[kind] += 1
        used.add(price)
    known = sum(priced.values())
    return Estimate(
        completeness="partial" if unknown and known else "unknown" if unknown else "complete",
        known_subtotal_usd=sum(subtotals.values()) if known else None,
        chat_usd=subtotals["chat"] if priced["chat"] else None,
        embedding_usd=subtotals["embedding"] if priced["embedding"] else None,
        unknown_attempts=unknown,
        provenance=tuple(sorted(used, key=lambda p: (p.version, p.deployment, p.effective_at))),
    )


def aggregate_estimates(estimates: list[Estimate]) -> Estimate:
    """Sum run estimates without turning missing amounts into zero."""
    if not estimates:
        return Estimate("complete", Decimal(0), Decimal(0), Decimal(0), 0, ())
    known = [e for e in estimates if e.known_subtotal_usd is not None]
    incomplete = any(e.completeness != "complete" for e in estimates)
    def category(name):
        amounts = [getattr(e, name) for e in estimates if getattr(e, name) is not None]
        return sum(amounts, Decimal(0)) if amounts else None
    return Estimate(
        "partial" if incomplete and known else "unknown" if incomplete else "complete",
        sum((e.known_subtotal_usd for e in known), Decimal(0)) if known else None,
        category("chat_usd"), category("embedding_usd"),
        sum(e.unknown_attempts for e in estimates),
        tuple(sorted({p for e in estimates for p in e.provenance},
                     key=lambda p: (p.version, p.deployment, p.effective_at))),
    )
