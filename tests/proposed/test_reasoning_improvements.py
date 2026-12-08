"""Synthetic regression cases for Proposed reasoning boundaries."""

from app.contracts.models import KnowledgeItem, Relationship, RetrievalResult
from app.engines.proposed.models import Validation
from app.engines.proposed.orchestrator import merge_knowledge


def item(name, *deps):
    return KnowledgeItem(knowledge_id=name, content=name * 8, rank=1, provenance="synthetic",
        relationships=tuple(Relationship(source_id=name, relation="depends_on", target_id=d) for d in deps))


def test_merge_reselects_new_closure_within_budget():
    old = RetrievalResult(items=(item("old"),))
    new = RetrievalResult(items=(item("new", "dep"), item("dep")))
    result = merge_knowledge(old, new, max_items=2, token_budget=10000, count_tokens=len)
    assert {i.knowledge_id for i in result.items} == {"new", "dep"}
    assert "context_dropped:old" in result.limits_reached


def test_merge_never_keeps_incomplete_dependency():
    result = merge_knowledge(RetrievalResult(items=()), RetrievalResult(items=(item("new", "absent"),)),
        max_items=2, token_budget=10000, count_tokens=len)
    assert not result.items
    assert "context_missing_dependency:new:absent" in result.limits_reached


def test_legacy_assessment_can_be_loaded_without_dimensions():
    value = Validation(verdict="ACCEPT", reason="ok", evidence="ok", correction=None,
        missing_knowledge=(), requirements=({"requirement":"total", "status":"SUPPORTED", "evidence":"ok"},))
    assert value.dimension_assessments == ()


def test_continuation_refreshes_knowledge_even_when_intent_label_is_unchanged():
    import asyncio
    from app.contracts.models import Interaction
    from app.engines.proposed.models import Decision, ExecutionBoard, IntentAssessment
    from app.engines.proposed.orchestrator import ProposedOrchestrator
    from app.observability.recorder import EvidenceRecorder
    from test_core import MemoryStore, context

    class Interpreter:
        async def run(self, request):
            return IntentAssessment(decision=Decision.PROCEED, intent="totals", knowledge_needs=("mapping",), reason="ok")

    class Retriever:
        def __init__(self):
            self.requests = []
        async def retrieve(self, request):
            self.requests.append(request)
            return RetrievalResult(items=(item("new"),))

    class Planner:
        async def run(self, request):
            from app.engines.proposed.models import Plan
            return Plan(decision="CLARIFY", sql=None, reason="fixture")

    ctx, store, retriever = context(), MemoryStore(), Retriever()
    old_intent = IntentAssessment(decision=Decision.PROCEED, intent="totals", knowledge_needs=("mapping",), reason="ok")
    previous = ExecutionBoard(run_id=ctx.run_id, original_question=ctx.original_question,
        stage="clarify", intent_assessment=old_intent, active_knowledge_context=RetrievalResult(items=(item("old"),)))
    ctx = ctx.model_copy(update={"interactions": (Interaction(clarification="Which scope?", reply="Only active"),)})
    board = asyncio.run(ProposedOrchestrator(Interpreter(), Planner(), retriever, None,
        EvidenceRecorder(store, ctx.run_id), store, "schema").run(ctx, previous))
    assert len(retriever.requests) == 1
    assert retriever.requests[0].history == ctx.interactions
    assert {x.knowledge_id for x in board.active_knowledge_context.items} == {"old", "new"}
