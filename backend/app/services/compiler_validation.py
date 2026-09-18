from __future__ import annotations

from pathlib import Path
import json
import subprocess
import tempfile

from app.config import settings


LANGUAGES = {
    ".py": "python", ".js": "javascript", ".jsx": "javascript", ".ts": "typescript", ".tsx": "typescript",
    ".go": "go", ".java": "java", ".cs": "csharp", ".rs": "rust", ".php": "php", ".rb": "ruby",
    ".kt": "kotlin", ".swift": "swift",
}


def _result(status: str, language: str | None, tool: str | None = None, diagnostics: list[str] | None = None) -> dict:
    return {"status": status, "language": language, "tool": tool, "diagnostics": (diagnostics or [])[:50]}


def validate_source_unit(files: list[dict[str, str]], *, timeout_seconds: int = 45) -> dict:
    """Run a real compiler/type-checker in a disposable networkless Docker container."""
    if not files:
        return _result("skipped", None, diagnostics=["No source files were supplied."])
    languages = {LANGUAGES.get(Path(item["filename"]).suffix.lower()) for item in files}
    if None in languages or len(languages) != 1:
        return _result("skipped", None, diagnostics=["Compiler validation requires one supported language per uploaded source unit."])
    language = next(iter(languages))
    try:
        with tempfile.TemporaryDirectory(prefix="orchestai-compiler-") as root:
            source = Path(root) / "source"
            source.mkdir()
            seen: set[str] = set()
            for item in files:
                filename = Path(item["filename"]).name
                if not filename or filename in seen:
                    return _result("skipped", language, diagnostics=["Uploaded source filenames must be unique after path sanitization."])
                seen.add(filename)
                (source / filename).write_text(item["code"], encoding="utf-8")
            command = [
                "docker", "run", "--rm", "--network", "none", "--memory", "1024m", "--cpus", "1",
                "--read-only", "--pids-limit", "256", "--security-opt", "no-new-privileges",
                "--tmpfs", "/tmp:rw,nosuid,size=256m",
                "--mount", f"type=bind,src={source.resolve()},dst=/workspace/source,readonly",
                settings.compiler_sandbox_image, language, "/workspace/source",
            ]
            completed = subprocess.run(command, capture_output=True, text=True, timeout=timeout_seconds, check=False)
    except FileNotFoundError:
        return _result("unavailable", language, diagnostics=["Docker is not installed or is not available on PATH."])
    except subprocess.TimeoutExpired:
        return _result("failed", language, diagnostics=["Compiler validation timed out."])
    except OSError as error:
        return _result("unavailable", language, diagnostics=[f"Compiler sandbox could not start: {error}"])
    output = (completed.stdout + "\n" + completed.stderr).strip()[-30_000:]
    try:
        payload = json.loads(completed.stdout.strip().splitlines()[-1])
        if isinstance(payload, dict) and payload.get("status") in {"passed", "failed", "unavailable"}:
            return _result(str(payload["status"]), language, str(payload.get("tool") or "compiler"), [str(item) for item in payload.get("diagnostics") or []])
    except (json.JSONDecodeError, IndexError):
        pass
    if completed.returncode == 125 or "Unable to find image" in output or "pull access denied" in output:
        return _result("unavailable", language, diagnostics=[f"Build the {settings.compiler_sandbox_image} image before compiler validation."])
    return _result("passed" if completed.returncode == 0 else "failed", language, "compiler", [line for line in output.splitlines() if line.strip()])
