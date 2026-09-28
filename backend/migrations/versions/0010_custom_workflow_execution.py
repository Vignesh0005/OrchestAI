"""custom workflow execution snapshots and checkpoints

Revision ID: 0010_custom_workflow_execution
Revises: 0009_software_findings
"""
from alembic import op
import sqlalchemy as sa

revision = "0010_custom_workflow_execution"
down_revision = "0009_software_findings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tasks", sa.Column("workflow_definition_id", sa.Uuid(), nullable=True))
    op.add_column("tasks", sa.Column("workflow_version", sa.Integer(), nullable=True))
    op.add_column("tasks", sa.Column("workflow_snapshot", sa.JSON(), nullable=True))
    op.add_column("tasks", sa.Column("workflow_warnings", sa.JSON(), nullable=True))
    op.create_index("ix_tasks_workflow_definition_id", "tasks", ["workflow_definition_id"])
    op.add_column("task_runs", sa.Column("workflow_snapshot", sa.JSON(), nullable=True))
    op.add_column("clarification_questions", sa.Column("kind", sa.String(24), nullable=False, server_default="clarification"))
    op.add_column("clarification_questions", sa.Column("run_id", sa.Uuid(), nullable=True))
    op.add_column("clarification_questions", sa.Column("step_position", sa.Integer(), nullable=True))
    op.add_column("clarification_questions", sa.Column("node_id", sa.String(80), nullable=True))
    op.add_column("clarification_questions", sa.Column("decision", sa.String(16), nullable=True))
    op.add_column("clarification_questions", sa.Column("resumed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_clarification_questions_kind", "clarification_questions", ["kind"])
    op.create_index("ix_clarification_questions_run_id", "clarification_questions", ["run_id"])
    op.create_foreign_key("fk_clarification_questions_run_id", "clarification_questions", "task_runs", ["run_id"], ["id"], ondelete="CASCADE")


def downgrade() -> None:
    op.drop_constraint("fk_clarification_questions_run_id", "clarification_questions", type_="foreignkey")
    op.drop_index("ix_clarification_questions_run_id", table_name="clarification_questions")
    op.drop_index("ix_clarification_questions_kind", table_name="clarification_questions")
    for column in ["resumed_at", "decision", "node_id", "step_position", "run_id", "kind"]:
        op.drop_column("clarification_questions", column)
    op.drop_column("task_runs", "workflow_snapshot")
    op.drop_index("ix_tasks_workflow_definition_id", table_name="tasks")
    for column in ["workflow_warnings", "workflow_snapshot", "workflow_version", "workflow_definition_id"]:
        op.drop_column("tasks", column)
