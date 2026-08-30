"""Add retrieval provenance metadata to task sources."""

from alembic import op
import sqlalchemy as sa

revision = "0004_source_provenance"
down_revision = "0003_software_pipeline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("task_sources")}
    if "provider" not in columns:
        op.add_column("task_sources", sa.Column("provider", sa.String(length=40), nullable=False, server_default="unknown"))
    if "content_hash" not in columns:
        op.add_column("task_sources", sa.Column("content_hash", sa.String(length=64), nullable=True))
    if "relevance_score" not in columns:
        op.add_column("task_sources", sa.Column("relevance_score", sa.Float(), nullable=True))
    indexes = {index["name"] for index in inspector.get_indexes("task_sources")}
    if "ix_task_sources_content_hash" not in indexes:
        op.create_index("ix_task_sources_content_hash", "task_sources", ["content_hash"])


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    indexes = {index["name"] for index in inspector.get_indexes("task_sources")}
    if "ix_task_sources_content_hash" in indexes:
        op.drop_index("ix_task_sources_content_hash", table_name="task_sources")
    columns = {column["name"] for column in inspector.get_columns("task_sources")}
    for column in ("relevance_score", "content_hash", "provider"):
        if column in columns:
            op.drop_column("task_sources", column)
