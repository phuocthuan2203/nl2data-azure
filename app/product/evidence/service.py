"""Shared product-safe projection for an already authorized run."""

from app.product.evidence.outcome import outcome_summary
from app.product.evidence.presentation import project_evidence


async def execution_evidence(manager, owner_id, run_id):
    evidence = await manager.evidence(owner_id, run_id)
    spans, _ = await manager.store.get_evidence(owner_id, run_id)
    results = await manager.store.get_candidate_results(owner_id, run_id)
    projected = project_evidence(evidence, spans, results)
    view = await manager.poll(owner_id, run_id)
    projected['outcome_summary'] = outcome_summary(view, projected['timeline'])
    return projected
