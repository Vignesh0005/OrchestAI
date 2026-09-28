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
    "citation-sourcing": AgentDefinition("citation-sourcing", "pipeline_hook", "Citation & Sourcing", "©", "Tracks claim provenance throughout research and strategy workflows and prepares attributable references.", ("Provenance", "References")),
    "report": AgentDefinition("report", "sequential_agent", "Report Agent", "D", "Combines validated outputs into clear reports.", ("Writing", "Reporting"), True),
    "planning": AgentDefinition("planning", "sequential_agent", "Planning Agent", "P", "Structures requirements and implementation plans.", ("Planning", "Architecture")),
    "design": AgentDefinition("design", "sequential_agent", "Design Agent", "D", "Defines components, architecture, interfaces, files, and trade-offs before coding.", ("Architecture", "Trade-offs")),
    "coding": AgentDefinition("coding", "sequential_agent", "Coding Agent", "C", "Creates, explains, and reviews software code.", ("Development", "Code Review")),
    "implementation-compliance": AgentDefinition("implementation-compliance", "quality_gate", "Implementation Compliance", "✓", "Rejects placeholder code and verifies that generated files implement the requested behavior.", ("Requirement coverage", "Placeholder detection", "Lifecycle safety")),
    "testing": AgentDefinition("testing", "quality_gate", "Testing Agent", "T", "Builds and runs tests in an isolated execution environment and returns evidence.", ("Testing", "Execution")),
    "code-review": AgentDefinition("code-review", "sequential_agent", "Code Review Agent", "R", "Reviews security, maintainability, conventions, and untested edge cases.", ("Security Review", "Maintainability")),
    "dependency-assumptions": AgentDefinition("dependency-assumptions", "sequential_agent", "Dependency Assumptions Agent", "D", "Lists every external dependency and the unverified behavior assumed by generated code.", ("Dependencies", "Assumption tracing")),
    "edge-case-enumeration": AgentDefinition("edge-case-enumeration", "sequential_agent", "Edge Case Enumeration Agent", "E", "Independently identifies edge cases and assesses handling by inspection.", ("Edge cases", "Coverage analysis")),
    "documentation-generator": AgentDefinition("documentation-generator", "sequential_agent", "Documentation Generator Agent", "G", "Produces target-language documentation and a usage example for generated code.", ("Documentation", "Examples")),
    "cross-file-consistency": AgentDefinition("cross-file-consistency", "sequential_agent", "Cross-File Consistency Agent", "X", "Maps internal references across uploaded files and flags unresolved symbols before design.", ("Reference resolution", "Module consistency")),
    "evaluation": AgentDefinition("evaluation", "quality_gate", "Evaluation Agent", "E", "Checks software output quality and requirement coverage.", ("Evaluation", "Validation")),
    "option-generation": AgentDefinition("option-generation", "sequential_agent", "Option Generation Agent", "O", "Produces distinct strategic alternatives.", ("Alternatives", "Ideation"), True),
    "risk-constraint": AgentDefinition("risk-constraint", "sequential_agent", "Risk & Constraint Agent", "R", "Surfaces dependencies, blockers, limits, and failure modes.", ("Risk", "Constraints"), True),
    "prioritization-decision": AgentDefinition("prioritization-decision", "quality_gate", "Prioritization & Decision Agent", "D", "Ranks options against explicit criteria and records the rationale.", ("Scoring", "Decisions"), True),
    "roadmap": AgentDefinition("roadmap", "sequential_agent", "Roadmap & Execution Agent", "M", "Turns the chosen strategy into milestones, owners, and sequencing.", ("Roadmaps", "Execution"), True),
    "data-profiling": AgentDefinition("data-profiling", "sequential_agent", "Data Profiling Agent", "P", "Summarizes real dataset columns, inferred types, and row counts before analysis.", ("Schema profiling", "Data quality")),
    "computation": AgentDefinition("computation", "sequential_agent", "Computation Agent", "Σ", "Writes pandas code that computes requested metrics inside the sandbox.", ("Pandas", "Analysis code")),
    "insight-generation": AgentDefinition("insight-generation", "sequential_agent", "Insight Generation Agent", "I", "Explains only the metrics produced by real sandbox execution.", ("Interpretation", "Traceability")),
    "migration-analysis": AgentDefinition("migration-analysis", "sequential_agent", "Migration Analysis Agent", "A", "Identifies semantic, type-system, API, and structural migration risks before translation.", ("Compatibility", "Risk analysis")),
    "code-migration": AgentDefinition("code-migration", "sequential_agent", "Code Migration Agent", "M", "Produces a complete translated single source file without rewriting local dependencies.", ("Translation", "Modernization")),
    "behavior-comparison": AgentDefinition("behavior-comparison", "sequential_agent", "Behavior Comparison Agent", "B", "Reviews behavioral differences and creates a manual verification checklist.", ("Behavior review", "Verification checklist")),
}

ACTIVITY_PIPELINES = {
    "research-report": (
        "clarification", "research", "analysis", "synthesis", "citation-sourcing",
        "verification", "report",
    ),
    "software-development": (
        "cross-file-consistency", "clarification", "design", "coding", "implementation-compliance", "dependency-assumptions", "edge-case-enumeration",
        "testing", "code-review", "documentation-generator", "evaluation", "report",
    ),
    "planning-strategy": (
        "clarification", "research", "analysis", "option-generation", "risk-constraint",
        "prioritization-decision", "roadmap",
    ),
    "data-analysis": ("data-profiling", "clarification", "computation", "insight-generation", "report"),
    "code-migration": ("clarification", "migration-analysis", "code-migration", "behavior-comparison", "report"),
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
