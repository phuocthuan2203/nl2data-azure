"""Shared interface for per-run, evidence-based cost estimation."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol, Sequence
from uuid import UUID

from app.contracts.models import TraceSpan, Usage


@dataclass(frozen=True, slots=True)
class RunCostEstimate:
    run_id: UUID
    estimated_cost: Decimal | None
    currency: str | None
    pricing_version: str | None
    complete: bool

    def __post_init__(self):
        if self.complete and (self.estimated_cost is None or not self.currency or not self.pricing_version):
            raise ValueError("complete estimate requires cost, currency and pricing version")
        if not self.complete and self.estimated_cost is not None:
            raise ValueError("incomplete estimate must not claim a total cost")
        if self.estimated_cost is not None and self.estimated_cost < 0:
            raise ValueError("cost must not be negative")


class RunCostEstimator(Protocol):
    async def estimate(self, run_id: UUID, spans: Sequence[TraceSpan],
                       usage: Sequence[Usage]) -> RunCostEstimate: ...
