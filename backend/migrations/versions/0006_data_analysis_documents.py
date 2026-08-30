"""Persist uploaded datasets and their parsed structural profiles."""

from alembic import op
import sqlalchemy as sa

revision = "0006_data_analysis_documents"
down_revision = "0005_claim_verification_reason"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("task_documents")}
    if "raw_content" not in columns:
        op.add_column("task_documents", sa.Column("raw_content", sa.LargeBinary(), nullable=True))
    if "structured_metadata" not in columns:
        op.add_column("task_documents", sa.Column("structured_metadata", sa.JSON(), nullable=True))


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("task_documents")}
    if "structured_metadata" in columns:
        op.drop_column("task_documents", "structured_metadata")
    if "raw_content" in columns:
        op.drop_column("task_documents", "raw_content")
