from time import perf_counter

import httpx

from app.config import Settings
from app.schemas import ModelSummary, OllamaHealth, OllamaTestResponse


class OllamaService:
    def __init__(self, config: Settings):
        self.config = config

    async def health(self) -> OllamaHealth:
        started = perf_counter()
        try:
            async with httpx.AsyncClient(
                base_url=self.config.ollama_base_url,
                timeout=self.config.ollama_timeout_seconds,
            ) as client:
                version_response = await client.get("/api/version")
                version_response.raise_for_status()
                tags_response = await client.get("/api/tags")
                tags_response.raise_for_status()
                running_response = await client.get("/api/ps")
                running_response.raise_for_status()

            installed_data = tags_response.json().get("models", [])
            loaded_names = {
                item.get("name") or item.get("model")
                for item in running_response.json().get("models", [])
            }
            models = [
                ModelSummary(
                    name=item.get("name") or item.get("model") or "unknown",
                    size_bytes=item.get("size"),
                    parameter_size=item.get("details", {}).get("parameter_size"),
                    quantization=item.get("details", {}).get("quantization_level"),
                    loaded=(item.get("name") or item.get("model")) in loaded_names,
                )
                for item in installed_data
            ]
            installed_names = {model.name for model in models}
            recommended_installed = self.config.general_model in installed_names
            return OllamaHealth(
                status="connected" if recommended_installed else "degraded",
                base_url=self.config.ollama_base_url,
                version=version_response.json().get("version"),
                latency_ms=round((perf_counter() - started) * 1000),
                models=models,
                recommended_model=self.config.general_model,
                recommended_model_installed=recommended_installed,
                message=(
                    "Ollama is ready."
                    if recommended_installed
                    else f"Ollama is connected, but {self.config.general_model} is not installed."
                ),
            )
        except (httpx.HTTPError, ValueError) as error:
            return OllamaHealth(
                status="unreachable",
                base_url=self.config.ollama_base_url,
                recommended_model=self.config.general_model,
                message=f"Could not reach Ollama: {type(error).__name__}",
            )

    async def test_generation(self, prompt: str, model: str | None = None) -> OllamaTestResponse:
        selected_model = model or self.config.general_model
        async with httpx.AsyncClient(
            base_url=self.config.ollama_base_url,
            timeout=max(self.config.ollama_timeout_seconds, 120),
        ) as client:
            response = await client.post(
                "/api/generate",
                json={
                    "model": selected_model,
                    "prompt": prompt,
                    "stream": False,
                    "keep_alive": "5m",
                    "options": {"num_ctx": 4096, "temperature": 0.1},
                },
            )
            response.raise_for_status()
        data = response.json()
        return OllamaTestResponse(
            model=data.get("model", selected_model),
            response=data.get("response", ""),
            total_duration_ms=_nanoseconds_to_ms(data.get("total_duration")),
            load_duration_ms=_nanoseconds_to_ms(data.get("load_duration")),
        )


def _nanoseconds_to_ms(value: int | None) -> int | None:
    return round(value / 1_000_000) if value is not None else None
