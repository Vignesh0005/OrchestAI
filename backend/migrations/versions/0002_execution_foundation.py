"""Add execution, provenance, clarification, plan, and document records."""
from alembic import op
from app import models

revision = "0002_execution_foundation"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None

TABLES = [
    models.TaskSource.__table__, models.Claim.__table__, models.PipelineRevision.__table__,
    models.TaskRun.__table__, models.AgentStepRun.__table__, models.ExecutionEvent.__table__,
    models.TaskResult.__table__, models.ClarificationQuestion.__table__,
    models.ExecutionPlan.__table__, models.TaskDocument.__table__,
]


def upgrade() -> None:
    models.Base.metadata.create_all(bind=op.get_bind(), tables=TABLES)


def downgrade() -> None:
    for table in reversed(TABLES):
        table.drop(bind=op.get_bind(), checkfirst=True)
