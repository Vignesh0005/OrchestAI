from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Claim, TaskSource
from app.schemas import AgentOutput


class ProvenanceRegistry:
    """Task-scoped persistent storage used by provenance pipeline hooks."""

    def __init__(self, db: Session, task_id: UUID) -> None:
        self.db = db
        self.task_id = task_id

    def record(self, agent_id: str, output: AgentOutput) -> None:
        for source in output.sources:
            self.db.merge(TaskSource(
                id=source.source_id,
                task_id=self.task_id,
                url=source.url,
                title=source.title,
                excerpt=source.excerpt,
                retrieved_at=source.retrieved_at,
            ))
        for claim in output.claims:
            self.db.merge(Claim(
                id=claim.claim_id,
                task_id=self.task_id,
                created_by_agent=agent_id,
                text=claim.text,
                confidence=claim.confidence,
                status=claim.status,
                verification_reason=claim.verification_reason,
                parent_claim_ids=[str(parent_id) for parent_id in claim.parent_claim_ids],
                source_refs=[str(source_id) for source_id in claim.source_refs],
            ))
        self.db.flush()

    def claims(self) -> list[Claim]:
        return list(self.db.scalars(select(Claim).where(Claim.task_id == self.task_id)))
