import asyncio
import json
from time import perf_counter

import httpx

from app.config import Settings
from app.schemas import ModelSummary, OllamaHealth, OllamaTestResponse


class OllamaService:
    def __init__(self, config: Settings):
        self.config = config

    def _headers(self) -> dict[str, str]:
        if not self.config.ollama_cloud_mode:
            return {}
        if not self.config.ollama_api_key:
            return {}
        return {"Authorization": f"Bearer {self.config.ollama_api_key}"}

    def _require_cloud_model(self, model: str) -> None:
        if not self.config.ollama_cloud_mode:
            return
        local_proxy = self.config.ollama_base_url.startswith(("http://127.0.0.1", "http://localhost"))
        if local_proxy and not model.endswith("-cloud"):
            raise ValueError(f"Cloud-only mode refuses non-cloud model: {model}")

    async def _post_with_retry(self, client: httpx.AsyncClient, path: str, payload: dict[str, object]) -> httpx.Response:
        """Retry only transient gateway, quota, connection, and timeout failures."""
        retryable_statuses = {429, 502, 503, 504}
        for attempt in range(3):
            try:
                response = await client.post(path, json=payload)
                response.raise_for_status()
                return response
            except httpx.HTTPStatusError as error:
                if error.response.status_code not in retryable_statuses or attempt == 2:
                    raise
                retry_after = error.response.headers.get("Retry-After")
                try:
                    delay = min(max(float(retry_after or 0), 0.5), 5.0)
                except ValueError:
                    delay = 0.5 * (2 ** attempt)
            except (httpx.ConnectError, httpx.ReadTimeout, httpx.ConnectTimeout):
                if attempt == 2:
                    raise
                delay = 0.5 * (2 ** attempt)
            await asyncio.sleep(delay)
        raise RuntimeError("Transient request retry loop exited unexpectedly.")

    async def health(self) -> OllamaHealth:
        started = perf_counter()
        try:
            if self.config.ollama_cloud_mode and not self.config.ollama_api_key:
                return OllamaHealth(
                    status="unreachable",
                    base_url=self.config.ollama_base_url,
                    recommended_model=self.config.general_model,
                    message="Ollama Cloud is selected, but OLLAMA_API_KEY is not configured.",
                )
            async with httpx.AsyncClient(
                base_url=self.config.ollama_base_url,
                timeout=self.config.ollama_timeout_seconds,
                headers=self._headers(),
            ) as client:
                tags_response = await client.get("/api/tags")
                tags_response.raise_for_status()
                version_response = None
                running_response = None
                if not self.config.ollama_cloud_mode:
                    version_response = await client.get("/api/version")
                    version_response.raise_for_status()
                    running_response = await client.get("/api/ps")
                    running_response.raise_for_status()

            installed_data = tags_response.json().get("models", [])
            loaded_names = set() if running_response is None else {
                item.get("name") or item.get("model")
                for item in running_response.json().get("models", [])
            }
            models = [
                ModelSummary(
                    name=item.get("name") or item.get("model") or "unknown",
                    size_bytes=item.get("size"),
                    parameter_size=item.get("details", {}).get("parameter_size"),
                    quantization=item.get("details", {}).get("quantization_level"),
                    loaded=self.config.ollama_cloud_mode or (item.get("name") or item.get("model")) in loaded_names,
                )
                for item in installed_data
            ]
            installed_names = {model.name for model in models}
            recommended_installed = self.config.general_model in installed_names
            return OllamaHealth(
                status="connected" if recommended_installed else "degraded",
                base_url=self.config.ollama_base_url,
                version="cloud" if version_response is None else version_response.json().get("version"),
                latency_ms=round((perf_counter() - started) * 1000),
                models=models,
                recommended_model=self.config.general_model,
                recommended_model_installed=recommended_installed,
                message=(
                    "Ollama Cloud is ready." if self.config.ollama_cloud_mode and recommended_installed else "Ollama is ready."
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
            headers=self._headers(),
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

    async def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        model: str | None = None,
        json_output: bool = False,
        response_schema: dict | None = None,
        max_tokens: int = 600,
    ) -> str:
        selected_model = model or self.config.general_model
        self._require_cloud_model(selected_model)
        payload: dict[str, object] = {
            "model": selected_model,
            "prompt": prompt,
            "stream": False,
            "keep_alive": "30m",
            "options": {"num_ctx": 4096, "num_predict": max_tokens, "temperature": 0.2},
        }
        if self.config.ollama_cloud_mode and selected_model.startswith("gpt-oss"):
            payload["think"] = "low"
        if system:
            payload["system"] = system
        if response_schema is not None and not self.config.ollama_cloud_mode:
            payload["format"] = response_schema
            payload["options"]["temperature"] = 0
        elif json_output and not self.config.ollama_cloud_mode:
            payload["format"] = "json"
        async with httpx.AsyncClient(
            base_url=self.config.ollama_base_url,
            timeout=max(self.config.ollama_timeout_seconds, 600),
            headers=self._headers(),
        ) as client:
            response = await self._post_with_retry(client, "/api/generate", payload)
        return response.json().get("response", "").strip()

    async def generate_json(self, prompt: str, *, system: str | None = None, model: str | None = None, max_tokens: int = 300, response_schema: dict | None = None) -> dict:
        if getattr(self.config, "ollama_cloud_mode", False) and response_schema is not None:
            prompt = f"{prompt}\n\nRequired JSON Schema:\n{json.dumps(response_schema, separators=(',', ':'))}"
        content = await self.generate(prompt, system=system, model=model, json_output=True, response_schema=response_schema, max_tokens=max_tokens)
        try:
            value = _decode_json_object(content)
        except json.JSONDecodeError as error:
            retry_prompt = f"""{prompt}

Your previous response was not valid JSON. Try once more. Return one complete, compact JSON object only: no Markdown fences, commentary, or text before or after it."""
            retry_content = await self.generate(
                retry_prompt,
                system=system,
                model=model,
                json_output=True,
                response_schema=response_schema,
                # Complete source/test files need at least the original budget.
                # A 1600-token ceiling truncated retries for 6000-token coding calls.
                max_tokens=max(max_tokens, min(max(max_tokens * 2, 700), 1600)),
            )
            try:
                value = _decode_json_object(retry_content)
            except json.JSONDecodeError as retry_error:
                raise ValueError("The model did not return valid JSON after one corrective retry.") from retry_error
        if not isinstance(value, dict):
            raise ValueError("The model response must be a JSON object.")
        return value


def _nanoseconds_to_ms(value: int | None) -> int | None:
    return round(value / 1_000_000) if value is not None else None


def _decode_json_object(content: str) -> object:
    cleaned = content.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        if start < 0:
            raise
        value, _ = json.JSONDecoder().raw_decode(cleaned[start:])
        return value
