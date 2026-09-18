import json
from types import SimpleNamespace

from app.services import compiler_validation


def test_compiler_validation_returns_real_sandbox_result(monkeypatch) -> None:
    payload = {"status": "passed", "tool": "tsc", "diagnostics": []}
    monkeypatch.setattr(compiler_validation.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(stdout=json.dumps(payload), stderr="", returncode=0))
    result = compiler_validation.validate_source_unit([
        {"filename": "models.ts", "code": "export interface User { id: string }"},
        {"filename": "main.ts", "code": "import { User } from './models'; const user: User = { id: '1' };"},
    ])
    assert result == {"status": "passed", "language": "typescript", "tool": "tsc", "diagnostics": []}


def test_compiler_validation_preserves_failure_diagnostics(monkeypatch) -> None:
    payload = {"status": "failed", "tool": "javac", "diagnostics": ["Main.java: incompatible types"]}
    monkeypatch.setattr(compiler_validation.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(stdout=json.dumps(payload), stderr="", returncode=0))
    result = compiler_validation.validate_source_unit([{"filename": "Main.java", "code": "class Main { int x = \"bad\"; }"}])
    assert result["status"] == "failed"
    assert "incompatible types" in result["diagnostics"][0]


def test_compiler_validation_skips_mixed_languages() -> None:
    result = compiler_validation.validate_source_unit([
        {"filename": "main.py", "code": "print('ok')"},
        {"filename": "main.go", "code": "package main"},
    ])
    assert result["status"] == "skipped"
