import asyncio
from types import SimpleNamespace

import pytest
import httpx

from app.services.ollama import OllamaService, _decode_json_object


def test_decode_json_accepts_fences_and_surrounding_text() -> None:
    assert _decode_json_object('```json\n{"ok": true}\n```') == {"ok": True}
    assert _decode_json_object('Result: {"ok": true} trailing') == {"ok": True}


def test_generate_json_retries_once_after_invalid_output(monkeypatch) -> None:
    service = OllamaService(object())
    responses = iter(["not json", '{"summary":"recovered"}'])

    async def fake_generate(*args, **kwargs):
        return next(responses)

    monkeypatch.setattr(service, "generate", fake_generate)
    assert asyncio.run(service.generate_json("prompt")) == {"summary": "recovered"}


def test_generate_json_fails_after_one_retry(monkeypatch) -> None:
    service = OllamaService(object())

    async def fake_generate(*args, **kwargs):
        return "still invalid"

    monkeypatch.setattr(service, "generate", fake_generate)
    with pytest.raises(ValueError, match="after one corrective retry"):
        asyncio.run(service.generate_json("prompt"))


def test_json_correction_preserves_large_source_file_budget(monkeypatch) -> None:
    service = OllamaService(object())
    budgets = []

    async def fake_generate(*args, **kwargs):
        budgets.append(kwargs["max_tokens"])
        return "truncated" if len(budgets) == 1 else '{"files": []}'

    monkeypatch.setattr(service, "generate", fake_generate)
    assert asyncio.run(service.generate_json("complete project", max_tokens=6000)) == {"files": []}
    assert budgets == [6000, 6000]


def test_cloud_only_local_proxy_rejects_local_model() -> None:
    service = OllamaService(SimpleNamespace(
        ollama_cloud_mode=True,
        ollama_base_url="http://127.0.0.1:11434",
        general_model="ministral-3:8b",
    ))
    with pytest.raises(ValueError, match="refuses non-cloud model"):
        asyncio.run(service.generate("prompt"))


def test_transient_gateway_failure_is_retried(monkeypatch) -> None:
    service = OllamaService(object())
    request = httpx.Request("POST", "https://example.test/api/generate")
    responses = [
        httpx.Response(502, request=request),
        httpx.Response(503, request=request),
        httpx.Response(200, request=request, json={"response": "ok"}),
    ]

    class Client:
        async def post(self, *args, **kwargs):
            return responses.pop(0)

    async def no_wait(_delay):
        return None

    monkeypatch.setattr("app.services.ollama.asyncio.sleep", no_wait)
    response = asyncio.run(service._post_with_retry(Client(), "/api/generate", {}))
    assert response.status_code == 200
    assert responses == []


def test_non_transient_client_error_is_not_retried(monkeypatch) -> None:
    service = OllamaService(object())
    calls = 0
    request = httpx.Request("POST", "https://example.test/api/generate")

    class Client:
        async def post(self, *args, **kwargs):
            nonlocal calls
            calls += 1
            return httpx.Response(400, request=request)

    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(service._post_with_retry(Client(), "/api/generate", {}))
    assert calls == 1
