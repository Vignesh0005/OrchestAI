from dataclasses import dataclass
from typing import Literal

from app.schemas import ClaimPayload


AgentKind = Literal["sequential_agent", "pipeline_hook", "quality_gate"]


@dataclass(frozen=True)
class AgentDefinition:
    id: str
    kind: AgentKind
    name: str
    icon: str
    description: str
    skills: tuple[str, ...]
    emits_claims: bool = False


AGENTS = {
    "orchestrator": AgentDefinition("orchestrator", "sequential_agent", "Orchestrator Agent", "O", "Plans workflows and delegates tasks.", ("Delegation", "Scheduling")),
    "clarification": AgentDefinition("clarification", "sequential_agent", "Clarification Agent", "C", "Finds missing requirements and asks focused questions.", ("Requirements", "Questioning")),
    "research": AgentDefinition("research", "sequential_agent", "Research Agent", "R", "Collects relevant information and evidence.", ("Research", "Extraction"), True),
    "analysis": AgentDefinition("analysis", "sequential_agent", "Analysis Agent", "A", "Finds patterns and generates insights.", ("Analysis", "Reasoning"), True),
    "verification": AgentDefinition("verification", "quality_gate", "Verification Agent", "V", "Cross-checks claims, contradictions, and confidence against evidence.", ("Fact checking", "Contradictions"), True),
    "synthesis": AgentDefinition("synthesis", "sequential_agent", "Synthesis Agent", "S", "Reconciles competing findings into a coherent narrative.", ("Reconciliation", "Narrative"), True),
    "citation-sourcing": AgentDefinition("citation-sourcing", "pipeline_hook", "Citation & Sourcing", "©", "Tracks claim provenance and prepares attributable references.", ("Provenance", "References")),
    "report": AgentDefinition("report", "sequential_agent", "Report Agent", "D", "Combines validated outputs into clear reports.", ("Writing", "Reporting"), True),
    "planning": AgentDefinition("planning", "sequential_agent", "Planning Agent", "P", "Structures requirements and implementation plans.", ("Planning", "Architecture")),
    "design": AgentDefinition("design", "sequential_agent", "Design Agent", "D", "Defines components, architecture, interfaces, files, and trade-offs before coding.", ("Architecture", "Trade-offs")),
    "coding": AgentDefinition("coding", "sequential_agent", "Coding Agent", "C", "Creates, explains, and reviews software code.", ("Development", "Code Review")),
    "testing": AgentDefinition("testing", "quality_gate", "Testing Agent", "T", "Builds and runs tests in an isolated execution environment and returns evidence.", ("Testing", "Execution")),
    "code-review": AgentDefinition("code-review", "sequential_agent", "Code Review Agent", "R", "Reviews security, maintainability, conventions, and untested edge cases.", ("Security Review", "Maintainability")),
    "evaluation": AgentDefinition("evaluation", "quality_gate", "Evaluation Agent", "E", "Checks software output quality and requirement coverage.", ("Evaluation", "Validation")),
    "option-generation": AgentDefinition("option-generation", "sequential_agent", "Option Generation Agent", "O", "Produces distinct strategic alternatives.", ("Alternatives", "Ideation"), True),
    "risk-constraint": AgentDefinition("risk-constraint", "sequential_agent", "Risk & Constraint Agent", "R", "Surfaces dependencies, blockers, limits, and failure modes.", ("Risk", "Constraints"), True),
    "prioritization-decision": AgentDefinition("prioritization-decision", "quality_gate", "Prioritization & Decision Agent", "D", "Ranks options against explicit criteria and records the rationale.", ("Scoring", "Decisions"), True),
    "roadmap": AgentDefinition("roadmap", "sequential_agent", "Roadmap & Execution Agent", "M", "Turns the chosen strategy into milestones, owners, and sequencing.", ("Roadmaps", "Execution"), True),
}

ACTIVITY_PIPELINES = {
    "research-report": (
        "clarification", "research", "analysis", "verification", "synthesis",
        "citation-sourcing", "report",
    ),
    "software-development": ("clarification", "design", "coding", "testing", "code-review", "report"),
    "planning-strategy": (
        "clarification", "research", "analysis", "option-generation", "risk-constraint",
        "prioritization-decision", "roadmap",
    ),
}

MAXIMUM_AUTOMATIC_REVISIONS = 1


@dataclass(frozen=True)
class GateDecision:
    action: Literal["continue", "revise", "continue-with-qualified-output"]
    unresolved_claim_ids: tuple[str, ...] = ()


def decide_quality_gate(claims: list[ClaimPayload], revisions_used: int) -> GateDecision:
    unresolved = tuple(
        str(claim.claim_id)
        for claim in claims
        if claim.status in {"contradicted", "unsupported"}
    )
    if not unresolved:
        return GateDecision("continue")
    if revisions_used < MAXIMUM_AUTOMATIC_REVISIONS:
        return GateDecision("revise", unresolved)
    return GateDecision("continue-with-qualified-output", unresolved)


def decide_testing_gate(has_failures: bool, has_execution_evidence: bool, revisions_used: int) -> GateDecision:
    if not has_execution_evidence:
        return GateDecision("continue-with-qualified-output", ("tests-not-run",))
    if not has_failures:
        return GateDecision("continue")
    if revisions_used < MAXIMUM_AUTOMATIC_REVISIONS:
        return GateDecision("revise", ("test-failure",))
    return GateDecision("continue-with-qualified-output", ("unresolved-test-failure",))


def code_review_blocks_release(severities: list[str]) -> bool:
    return "blocking" in severities
