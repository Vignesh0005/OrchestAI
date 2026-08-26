"""Baseline the existing OrchestAI authentication and task schema."""
from alembic import op
from app.database import Base
from app import models  # noqa: F401

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind(), tables=[models.User.__table__, models.Task.__table__])


def downgrade() -> None:
    pass
