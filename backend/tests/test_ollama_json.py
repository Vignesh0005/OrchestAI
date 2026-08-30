import asyncio
from types import SimpleNamespace

import pytest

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


def test_cloud_only_local_proxy_rejects_local_model() -> None:
    service = OllamaService(SimpleNamespace(
        ollama_cloud_mode=True,
        ollama_base_url="http://127.0.0.1:11434",
        general_model="ministral-3:8b",
    ))
    with pytest.raises(ValueError, match="refuses non-cloud model"):
        asyncio.run(service.generate("prompt"))
