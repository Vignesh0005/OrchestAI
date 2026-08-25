from typing import Literal

from pydantic import BaseModel, Field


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
    description: str
    default_agents: list[str]
