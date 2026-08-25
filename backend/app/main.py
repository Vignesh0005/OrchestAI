from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import httpx

from app.config import settings
from app.schemas import (
    ActivityDefinition,
    OllamaHealth,
    OllamaTestRequest,
    OllamaTestResponse,
    ServiceHealth,
    SystemStatus,
)
from app.services.ollama import OllamaService


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Backend API for OrchestAI's activity-first multi-agent workflows.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
ollama = OllamaService(settings)

ACTIVITIES = [
    ActivityDefinition(
        id="research-report",
        name="Research and Report",
        description="Collect evidence, analyze it, and create a structured report.",
        default_agents=["research", "analysis", "evaluation", "report"],
    ),
    ActivityDefinition(
        id="software-development",
        name="Software Development",
        description="Plan, implement, review, and document a software task.",
        default_agents=["planning", "coding", "evaluation", "report"],
    ),
    ActivityDefinition(
        id="planning-strategy",
        name="Planning and Strategy",
        description="Turn an objective into an evidence-informed actionable plan.",
        default_agents=["research", "planning", "analysis", "evaluation", "report"],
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
