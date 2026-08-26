from uuid import UUID

from sqlalchemy.orm import Session

from app.models import (
    CodeChangeRecord, DesignDecisionRecord, ReviewFindingRecord,
    SoftwareRequirementRecord, TestEvidenceRecord,
)
from app.schemas import SoftwareAgentOutput


class SoftwareAuditRegistry:
    """Persists requirement-to-change-to-test lineage for one software task."""

    def __init__(self, db: Session, task_id: UUID) -> None:
        self.db = db
        self.task_id = task_id

    def record(self, output: SoftwareAgentOutput) -> None:
        requirement_ids = {item.requirement_id for item in output.requirements}
        decision_ids = {item.decision_id for item in output.design_decisions}
        change_ids = {item.change_id for item in output.changes}
        for decision in output.design_decisions:
            if not set(decision.requirement_ids) <= requirement_ids:
                raise ValueError("A design decision references an unknown requirement.")
        for change in output.changes:
            if not set(change.requirement_ids) <= requirement_ids or not set(change.decision_ids) <= decision_ids:
                raise ValueError("A code change contains invalid lineage references.")
        for evidence in output.tests:
            if not set(evidence.requirement_ids) <= requirement_ids or not set(evidence.change_ids) <= change_ids:
                raise ValueError("Test evidence contains invalid lineage references.")
        for finding in output.review_findings:
            if not set(finding.change_ids) <= change_ids:
                raise ValueError("A review finding references an unknown code change.")

        for item in output.requirements:
            self.db.merge(SoftwareRequirementRecord(id=item.requirement_id, task_id=self.task_id, text=item.text, acceptance_criteria=item.acceptance_criteria))
        for item in output.design_decisions:
            self.db.merge(DesignDecisionRecord(id=item.decision_id, task_id=self.task_id, requirement_ids=[str(value) for value in item.requirement_ids], title=item.title, approach=item.approach, tradeoffs=item.tradeoffs, affected_files=item.affected_files))
        for item in output.changes:
            self.db.merge(CodeChangeRecord(id=item.change_id, task_id=self.task_id, requirement_ids=[str(value) for value in item.requirement_ids], decision_ids=[str(value) for value in item.decision_ids], file=item.file, symbols=item.symbols, operation=item.operation, description=item.description, status=item.status))
        for item in output.tests:
            self.db.merge(TestEvidenceRecord(id=item.test_id, task_id=self.task_id, requirement_ids=[str(value) for value in item.requirement_ids], change_ids=[str(value) for value in item.change_ids], status=item.status, command=item.command, exit_code=item.exit_code, output_summary=item.output_summary, executed=item.executed))
        for item in output.review_findings:
            self.db.merge(ReviewFindingRecord(id=item.finding_id, task_id=self.task_id, change_ids=[str(value) for value in item.change_ids], category=item.category, severity=item.severity, description=item.description, recommendation=item.recommendation))
        self.db.flush()
