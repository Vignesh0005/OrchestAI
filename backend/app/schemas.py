from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ServiceHealth(BaseModel):
    status: Literal["ok"] = "ok"
    service: str
    version: str
    environment: str


class ModelSummary(BaseModel):
    name: str
    size_bytes: int | None = None
    parameter_size: str | None = None
    quantization: str | None = None
    loaded: bool = False


class OllamaHealth(BaseModel):
    status: Literal["connected", "unreachable", "degraded"]
    base_url: str
    version: str | None = None
    latency_ms: int | None = None
    models: list[ModelSummary] = Field(default_factory=list)
    recommended_model: str
    recommended_model_installed: bool = False
    message: str


class SystemStatus(BaseModel):
    api: ServiceHealth
    ollama: OllamaHealth


class OllamaTestRequest(BaseModel):
    prompt: str = Field(default="Reply with exactly: OrchestAI connection successful", min_length=1, max_length=500)
    model: str | None = None


class OllamaTestResponse(BaseModel):
    model: str
    response: str
    total_duration_ms: int | None = None
    load_duration_ms: int | None = None


class ActivityDefinition(BaseModel):
    id: str
    name: str
    marker: str
    description: str
    default_agents: list[str]
    prompt: str


class AgentDefinitionResponse(BaseModel):
    id: str
    name: str
    icon: str
    description: str
    skills: list[str]
    execution_type: Literal["sequential_agent", "pipeline_hook", "quality_gate"]


class SourceReference(BaseModel):
    source_id: UUID = Field(default_factory=uuid4)
    url: str | None = None
    title: str
    excerpt: str | None = None
    retrieved_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ClaimPayload(BaseModel):
    claim_id: UUID = Field(default_factory=uuid4)
    text: str = Field(min_length=1)
    parent_claim_ids: list[UUID] = Field(default_factory=list)
    source_refs: list[UUID] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)
    status: Literal["unverified", "verified", "contradicted", "unsupported"] = "unverified"
    verification_reason: str | None = None


class AgentOutput(BaseModel):
    content: str
    claims: list[ClaimPayload] = Field(default_factory=list)
    sources: list[SourceReference] = Field(default_factory=list)


class QualityGatePolicy(BaseModel):
    maximum_automatic_revisions: int = 1
    unresolved_claim_action: Literal["exclude-or-qualify"] = "exclude-or-qualify"


class SignUpRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=72)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        email = value.strip().lower()
        if "@" not in email or email.startswith("@") or email.endswith("@"):
            raise ValueError("Enter a valid email address.")
        return email


class SignInRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=72)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    email: str
    created_at: datetime


class AuthResponse(BaseModel):
    user: UserResponse


class TaskCreateRequest(BaseModel):
    prompt: str = Field(min_length=20, max_length=10_000)
    activity_id: Literal["research-report", "software-development", "planning-strategy", "data-analysis", "code-migration", "custom-workflow"]
    workflow_id: UUID | None = None
    priority: Literal["low", "medium", "high"] = "medium"
    agent_selection: Literal["automatic", "manual"] = "automatic"
    selected_agents: list[str] | None = None

    @field_validator("selected_agents")
    @classmethod
    def validate_selected_agents(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned = list(dict.fromkeys(item.strip().lower() for item in value if item.strip()))
        allowed = {
            "orchestrator", "clarification", "research", "analysis", "planning", "coding",
            "evaluation", "verification", "synthesis", "citation-sourcing", "report",
            "option-generation", "risk-constraint", "prioritization-decision", "roadmap",
            "design", "testing", "code-review",
            "data-profiling", "computation", "insight-generation",
            "migration-analysis", "code-migration", "behavior-comparison",
            "dependency-assumptions", "edge-case-enumeration", "documentation-generator",
            "cross-file-consistency",
        }
        if any(item not in allowed for item in cleaned):
            raise ValueError("One or more selected agents are invalid.")
        return cleaned


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    prompt: str
    activity_id: str | None
    priority: str
    agent_selection: str
    selected_agents: list[str] | None
    workflow_definition_id: UUID | None = None
    workflow_version: int | None = None
    workflow_warnings: list[dict] | None = None
    status: str
    queue_position: int | None = None
    created_at: datetime
    updated_at: datetime


class WorkflowNode(BaseModel):
    id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    type: Literal["start", "agent", "approval", "end"]
    agent_id: str | None = Field(default=None, max_length=60)
    label: str = Field(min_length=1, max_length=120)
    config: dict = Field(default_factory=dict)


class WorkflowEdge(BaseModel):
    source: str = Field(min_length=1, max_length=80)
    target: str = Field(min_length=1, max_length=80)


class WorkflowDefinitionUpsert(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    description: str = Field(default="", max_length=2000)
    nodes: list[WorkflowNode] = Field(min_length=2, max_length=30)
    edges: list[WorkflowEdge] = Field(min_length=1, max_length=60)
    status: Literal["draft", "published"] = "draft"


class WorkflowDefinitionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    user_id: UUID
    name: str
    description: str
    nodes: list[dict]
    edges: list[dict]
    status: str
    version: int
    created_at: datetime
    updated_at: datetime


class ClarificationCreate(BaseModel):
    question: str = Field(min_length=3, max_length=2000)


class ClarificationAnswer(BaseModel):
    answer: str = Field(min_length=1, max_length=10_000)
    decision: Literal["approve", "reject"] | None = None


class ClarificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    task_id: UUID
    question: str
    answer: str | None
    kind: str = "clarification"
    run_id: UUID | None = None
    step_position: int | None = None
    node_id: str | None = None
    decision: str | None = None
    created_at: datetime
    answered_at: datetime | None


class PlanStep(BaseModel):
    agent_id: str
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    node_id: str | None = None
    node_type: Literal["agent", "approval"] = "agent"
    instructions: str = Field(default="", max_length=10_000)


class ExecutionPlanUpsert(BaseModel):
    steps: list[PlanStep] = Field(min_length=1, max_length=30)


class ExecutionPlanApproval(BaseModel):
    approved: bool
    edited_steps: list[PlanStep] | None = None


class ExecutionPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    task_id: UUID
    steps: list[dict]
    status: str
    approved_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AgentStepRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    agent_id: str
    position: int
    status: str
    attempt: int
    output: dict | None
    error: str | None
    started_at: datetime | None
    completed_at: datetime | None


class TaskRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    task_id: UUID
    status: str
    current_step: int
    started_at: datetime | None
    completed_at: datetime | None
    error: str | None
    workflow_snapshot: dict | None = None
    created_at: datetime
    steps: list[AgentStepRunResponse] = Field(default_factory=list)


class ExecutionEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    run_id: UUID
    event_type: str
    payload: dict
    created_at: datetime


class TaskResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    task_id: UUID
    content: str
    structured_output: dict | None
    created_at: datetime
    updated_at: datetime


class TaskDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    task_id: UUID
    filename: str
    content_type: str
    size_bytes: int
    sha256: str
    structured_metadata: dict | None = None
    created_at: datetime


class GeneratedFileArtifactResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    task_id: UUID
    run_id: UUID
    path: str
    artifact_type: str
    language: str
    sha256: str
    generation_attempt: int
    parse_status: str
    execution_status: str
    test_summary: dict
    created_at: datetime


class SoftwareRequirement(BaseModel):
    requirement_id: UUID = Field(default_factory=uuid4)
    text: str = Field(min_length=1)
    acceptance_criteria: list[str] = Field(default_factory=list)


class DesignDecisionPayload(BaseModel):
    decision_id: UUID = Field(default_factory=uuid4)
    requirement_ids: list[UUID]
    title: str
    approach: str
    tradeoffs: list[str] = Field(default_factory=list)
    affected_files: list[str] = Field(default_factory=list)


class CodeChangePayload(BaseModel):
    change_id: UUID = Field(default_factory=uuid4)
    requirement_ids: list[UUID]
    decision_ids: list[UUID] = Field(default_factory=list)
    file: str
    symbols: list[str] = Field(default_factory=list)
    operation: Literal["created", "modified", "deleted"]
    description: str
    status: Literal["implemented", "partial", "deferred"] = "implemented"


class TestEvidencePayload(BaseModel):
    test_id: UUID = Field(default_factory=uuid4)
    requirement_ids: list[UUID] = Field(default_factory=list)
    change_ids: list[UUID] = Field(default_factory=list)
    executed: bool = False
    status: Literal["passed", "failed", "partial", "not_run"]
    command: str | None = None
    exit_code: int | None = None
    output_summary: str

    @field_validator("status")
    @classmethod
    def passed_requires_execution(cls, value: str, info):
        if value == "passed" and not info.data.get("executed", False):
            raise ValueError("A test cannot pass without real execution evidence.")
        return value


class ReviewFindingPayload(BaseModel):
    finding_id: UUID = Field(default_factory=uuid4)
    change_ids: list[UUID] = Field(default_factory=list)
    category: Literal["security", "maintainability", "style", "edge-case"]
    severity: Literal["advisory", "requires_attention", "blocking"]
    description: str
    recommendation: str


class SoftwareAgentOutput(BaseModel):
    content: str
    requirements: list[SoftwareRequirement] = Field(default_factory=list)
    design_decisions: list[DesignDecisionPayload] = Field(default_factory=list)
    changes: list[CodeChangePayload] = Field(default_factory=list)
    tests: list[TestEvidencePayload] = Field(default_factory=list)
    review_findings: list[ReviewFindingPayload] = Field(default_factory=list)
