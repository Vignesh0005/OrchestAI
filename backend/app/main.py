import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import httpx

from app.config import settings
from app.schemas import (
    ActivityDefinition,
    AgentDefinitionResponse,
    OllamaHealth,
    OllamaTestRequest,
    OllamaTestResponse,
    ServiceHealth,
    SystemStatus,
)
from app.services.ollama import OllamaService
from app.services.pipeline import AGENTS
from app.routers.auth import router as auth_router
from app.routers.tasks import router as tasks_router
from app.routers.workflow import router as workflow_router
from app.routers.documents import router as documents_router
from app.routers.workflow_definitions import router as workflow_definitions_router
from app.services.queue_worker import automatic_queue_worker


@asynccontextmanager
async def lifespan(_: FastAPI):
    stop_event = asyncio.Event()
    worker = asyncio.create_task(automatic_queue_worker(stop_event)) if settings.automatic_queue_enabled else None
    try:
        yield
    finally:
        stop_event.set()
        if worker:
            await worker


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Backend API for OrchestAI's activity-first multi-agent workflows.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
ollama = OllamaService(settings)
app.include_router(auth_router)
app.include_router(tasks_router)
app.include_router(workflow_router)
app.include_router(documents_router)
app.include_router(workflow_definitions_router)

ACTIVITIES = [
    ActivityDefinition(
        id="research-report",
        name="Research & Report",
        marker="01",
        description="Collect, verify, reconcile, and cite evidence in a structured report.",
        default_agents=["clarification", "research", "analysis", "synthesis", "citation-sourcing", "verification", "report"],
        prompt="Research a current technology topic, compare the strongest evidence, and create a structured report with recommendations.",
    ),
    ActivityDefinition(
        id="software-development",
        name="Software Design & Code Advisory",
        marker="02",
        description="Clarify, design, implement, execute tests, review, and document a software change.",
        default_agents=["cross-file-consistency", "clarification", "design", "coding", "implementation-compliance", "dependency-assumptions", "edge-case-enumeration", "testing", "code-review", "documentation-generator", "evaluation", "report"],
        prompt="Design and implement a software feature, including requirements, architecture, code, review, and documentation.",
    ),
    ActivityDefinition(
        id="planning-strategy",
        name="Planning & Strategy",
        marker="03",
        description="Compare strategic options, resolve constraints, and produce an executable roadmap.",
        default_agents=["clarification", "research", "analysis", "option-generation", "risk-constraint", "prioritization-decision", "roadmap"],
        prompt="Analyze a business goal, compare possible strategies, and produce a practical action plan with risks and recommendations.",
    ),
    ActivityDefinition(
        id="data-analysis",
        name="Data Analysis & Insights",
        marker="04",
        description="Compute real metrics from CSV/XLSX data in a sandbox and produce verified charts and insights.",
        default_agents=["data-profiling", "clarification", "computation", "insight-generation", "report"],
        prompt="Analyze the uploaded dataset, calculate the requested metrics, visualize the important results, and explain the insights.",
    ),
    ActivityDefinition(
        id="code-migration",
        name="Code Migration Assistant",
        marker="05",
        description="Translate one source file while identifying compatibility risks and manual verification points.",
        default_agents=["clarification", "migration-analysis", "code-migration", "behavior-comparison", "report"],
        prompt="Migrate the uploaded source file to the requested language or framework version while preserving its behavior and documenting every manual verification point.",
    ),
    ActivityDefinition(
        id="custom-workflow",
        name="Custom Workflow",
        marker="06",
        description="Run one of your published sequential workflows through the standard OrchestAI execution engine.",
        default_agents=[],
        prompt="Choose a published workflow and describe the result you want it to produce.",
    ),
]


def api_health() -> ServiceHealth:
    return ServiceHealth(
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
    )


@app.get("/api/health", response_model=ServiceHealth, tags=["system"])
async def health() -> ServiceHealth:
    return api_health()


@app.get("/api/system/ollama/health", response_model=OllamaHealth, tags=["system"])
async def ollama_health() -> OllamaHealth:
    return await ollama.health()


@app.get("/api/system/status", response_model=SystemStatus, tags=["system"])
async def system_status() -> SystemStatus:
    return SystemStatus(api=api_health(), ollama=await ollama.health())


@app.post("/api/system/ollama/test", response_model=OllamaTestResponse, tags=["system"])
async def test_ollama(request: OllamaTestRequest) -> OllamaTestResponse:
    try:
        return await ollama.test_generation(request.prompt, request.model)
    except httpx.HTTPStatusError as error:
        detail = error.response.text[:500] or "Ollama rejected the test request."
        raise HTTPException(status_code=502, detail=detail) from error
    except httpx.HTTPError as error:
        raise HTTPException(status_code=503, detail="Ollama is unavailable.") from error


@app.get("/api/activities", response_model=list[ActivityDefinition], tags=["activities"])
async def list_activities() -> list[ActivityDefinition]:
    return ACTIVITIES


@app.get("/api/agents", response_model=list[AgentDefinitionResponse], tags=["activities"])
async def list_agents() -> list[AgentDefinitionResponse]:
    return [
        AgentDefinitionResponse(
            id=agent.id,
            name=agent.name,
            icon=agent.icon,
            description=agent.description,
            skills=list(agent.skills),
            execution_type=agent.kind,
        )
        for agent in AGENTS.values()
    ]
