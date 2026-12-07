"""Create the five application tables.

Revision ID: 0001_application
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_application"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    uuid = postgresql.UUID(as_uuid=True)
    json = postgresql.JSONB()
    op.create_table(
        "runs",
        sa.Column("run_id", uuid, primary_key=True),
        sa.Column("owner_id", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("context", json, nullable=False),
        sa.Column("initial_action", sa.String()),
        sa.Column("terminal_action", sa.String()),
        sa.Column("outcome_reason", sa.Text()),
        sa.Column("response", json),
        sa.Column("error", json),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_runs_owner_id", "runs", ["owner_id"])
    op.create_index("ix_runs_status", "runs", ["status"])
    op.create_table(
        "messages",
        sa.Column("message_id", uuid, primary_key=True),
        sa.Column("run_id", uuid, sa.ForeignKey("runs.run_id"), nullable=False),
        sa.Column("data", json, nullable=False),
    )
    op.create_index("ix_messages_run_id", "messages", ["run_id"])
    op.create_table(
        "trace_spans",
        sa.Column("span_id", uuid, primary_key=True),
        sa.Column("run_id", uuid, sa.ForeignKey("runs.run_id"), nullable=False),
        sa.Column("parent_span_id", uuid),
        sa.Column("data", json, nullable=False),
        sa.UniqueConstraint("run_id", "span_id"),
        sa.ForeignKeyConstraint(
            ["run_id", "parent_span_id"], ["trace_spans.run_id", "trace_spans.span_id"]
        ),
    )
    op.create_index("ix_trace_spans_run_id", "trace_spans", ["run_id"])
    op.create_table(
        "query_results",
        sa.Column("result_id", uuid, primary_key=True),
        sa.Column("run_id", uuid, sa.ForeignKey("runs.run_id"), nullable=False),
        sa.Column("span_id", uuid),
        sa.Column("data", json, nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id", "span_id"], ["trace_spans.run_id", "trace_spans.span_id"]
        ),
    )
    op.create_index("ix_query_results_run_id", "query_results", ["run_id"])
    op.create_table(
        "llm_usage",
        sa.Column("invocation_id", uuid, primary_key=True),
        sa.Column("run_id", uuid, sa.ForeignKey("runs.run_id"), nullable=False),
        sa.Column("span_id", uuid, nullable=False),
        sa.Column("data", json, nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id", "span_id"], ["trace_spans.run_id", "trace_spans.span_id"]
        ),
    )
    op.create_index("ix_llm_usage_run_id", "llm_usage", ["run_id"])


def downgrade():
    for table in ("llm_usage", "query_results", "trace_spans", "messages", "runs"):
        op.drop_table(table)
