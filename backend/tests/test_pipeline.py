import pytest
from pydantic import ValidationError

from app.schemas import ClaimPayload, TestEvidencePayload as EvidencePayload
from app.services.pipeline import ACTIVITY_PIPELINES, AGENTS, code_review_blocks_release, decide_quality_gate, decide_testing_gate


def test_citation_sourcing_uses_hook_execution_model() -> None:
    assert AGENTS["citation-sourcing"].kind == "pipeline_hook"
    assert AGENTS["verification"].kind == "quality_gate"


def test_quality_gate_allows_one_revision_then_qualifies() -> None:
    claim = ClaimPayload(text="An unsupported claim", confidence=0.2, status="unsupported")
    first = decide_quality_gate([claim], revisions_used=0)
    final = decide_quality_gate([claim], revisions_used=1)
    assert first.action == "revise"
    assert final.action == "continue-with-qualified-output"
    assert first.unresolved_claim_ids == (str(claim.claim_id),)


def test_derived_claim_keeps_parent_lineage() -> None:
    parent = ClaimPayload(text="Source finding", confidence=0.9)
    derived = ClaimPayload(
        text="Synthesized finding",
        parent_claim_ids=[parent.claim_id],
        confidence=0.8,
    )
    assert derived.claim_id != parent.claim_id
    assert derived.parent_claim_ids == [parent.claim_id]


def test_software_pipeline_execution_types_and_gate() -> None:
    assert AGENTS["testing"].kind == "quality_gate"
    assert AGENTS["implementation-compliance"].kind == "quality_gate"
    assert AGENTS["code-review"].kind == "sequential_agent"
    assert decide_testing_gate(True, True, 0).action == "revise"
    assert decide_testing_gate(True, True, 1).action == "continue-with-qualified-output"
    assert decide_testing_gate(False, False, 0).unresolved_claim_ids == ("tests-not-run",)
    assert code_review_blocks_release(["advisory", "blocking"])
    assert ACTIVITY_PIPELINES["software-development"] == (
        "cross-file-consistency", "clarification", "design", "coding", "implementation-compliance", "dependency-assumptions", "edge-case-enumeration",
        "testing", "code-review", "documentation-generator", "evaluation", "report",
    )


def test_test_cannot_pass_without_execution_evidence() -> None:
    with pytest.raises(ValidationError):
        EvidencePayload(status="passed", executed=False, output_summary="Inspected only")
