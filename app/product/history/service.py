"""Owner-scoped durable question history."""

from sqlalchemy import select
from app.persistence.schema import Run
from app.product.auth import require_active
from app.product.schema import Admission


async def history(sessions, principal, limit: int = 20, offset: int = 0):
    require_active(principal)
    if not 1 <= limit <= 100 or offset < 0:
        raise ValueError("invalid pagination")
    async with sessions() as session:
        rows = (await session.scalars(
            select(Run).join(Admission, Admission.run_id == Run.run_id)
            .where(Admission.user_id == principal.user_id, Admission.deleted_at.is_(None), Run.owner_id == principal.owner_id)
            .order_by(Run.created_at.desc(), Run.run_id.desc()).limit(limit + 1).offset(offset)
        )).all()
        return {"items": [{"run_id": row.run_id, "question": row.context["original_question"],
                           "engine": row.context["engine"], "created_at": row.created_at,
                           "status": row.status, "outcome_reason": row.outcome_reason}
                          for row in rows[:limit]],
                "next_offset": offset + limit if len(rows) > limit else None}
