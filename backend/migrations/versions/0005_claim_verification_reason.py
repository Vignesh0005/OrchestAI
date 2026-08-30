"""Persist claim verification diagnostics."""

from alembic import op
import sqlalchemy as sa

revision = "0005_claim_verification_reason"
down_revision = "0004_source_provenance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("claims")}
    if "verification_reason" not in columns:
        op.add_column("claims", sa.Column("verification_reason", sa.Text(), nullable=True))


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("claims")}
    if "verification_reason" in columns:
        op.drop_column("claims", "verification_reason")
