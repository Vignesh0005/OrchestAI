"""Add one merged software finding registry per task run."""

from alembic import op
import sqlalchemy as sa

revision = "0009_software_findings"
down_revision = "0008_generated_file_artifacts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "software_findings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("files", sa.JSON(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["task_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "fingerprint", name="uq_software_findings_run_fingerprint"),
    )
    for column in ("task_id", "run_id", "fingerprint", "kind", "severity", "status"):
        op.create_index(f"ix_software_findings_{column}", "software_findings", [column])


def downgrade() -> None:
    op.drop_table("software_findings")
