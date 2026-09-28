"""Persist generated software files and execution evidence."""

from alembic import op
import sqlalchemy as sa

revision = "0008_generated_file_artifacts"
down_revision = "0007_workflow_definitions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "generated_file_artifacts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("path", sa.String(length=1000), nullable=False),
        sa.Column("artifact_type", sa.String(length=24), nullable=False),
        sa.Column("language", sa.String(length=40), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("generation_attempt", sa.Integer(), nullable=False),
        sa.Column("parse_status", sa.String(length=24), nullable=False),
        sa.Column("execution_status", sa.String(length=24), nullable=False),
        sa.Column("test_summary", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["task_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_generated_file_artifacts_task_id", "generated_file_artifacts", ["task_id"])
    op.create_index("ix_generated_file_artifacts_run_id", "generated_file_artifacts", ["run_id"])
    op.create_index("ix_generated_file_artifacts_artifact_type", "generated_file_artifacts", ["artifact_type"])
    op.create_index("ix_generated_file_artifacts_sha256", "generated_file_artifacts", ["sha256"])


def downgrade() -> None:
    op.drop_table("generated_file_artifacts")
