"""Add auditable software-development lineage records."""
from alembic import op
from app import models

revision = "0003_software_pipeline"
down_revision = "0002_execution_foundation"
branch_labels = None
depends_on = None

TABLES = [
    models.SoftwareRequirementRecord.__table__, models.DesignDecisionRecord.__table__,
    models.CodeChangeRecord.__table__, models.TestEvidenceRecord.__table__,
    models.ReviewFindingRecord.__table__,
]


def upgrade() -> None:
    models.Base.metadata.create_all(bind=op.get_bind(), tables=TABLES)


def downgrade() -> None:
    for table in reversed(TABLES):
        table.drop(bind=op.get_bind(), checkfirst=True)
