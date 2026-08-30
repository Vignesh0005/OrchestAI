from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import subprocess
import tempfile

from app.config import settings


@dataclass(frozen=True)
class SandboxResult:
    stdout: str = ""
    stderr: str = ""
    exit_code: int = -1
    output_files: dict[str, bytes] = field(default_factory=dict)
    timed_out: bool = False
    error: str | None = None


def run_sandboxed(
    code: str,
    language: str = "python",
    input_files: dict[str, bytes] | None = None,
    timeout_seconds: int = 30,
    memory_limit_mb: int = 512,
) -> SandboxResult:
    """Execute untrusted analysis code in a disposable, networkless Docker container."""
    if language.lower() != "python":
        return SandboxResult(error=f"Unsupported sandbox language: {language}")
    if not code.strip():
        return SandboxResult(error="No code was supplied to the sandbox.")

    try:
        with tempfile.TemporaryDirectory(prefix="orchestai-sandbox-") as root:
            root_path = Path(root)
            run_dir, input_dir, output_dir = (root_path / name for name in ("run", "input", "output"))
            for directory in (run_dir, input_dir, output_dir):
                directory.mkdir()
            (run_dir / "analysis.py").write_text(code, encoding="utf-8")
            for filename, content in (input_files or {}).items():
                safe_name = Path(filename).name
                if not safe_name:
                    continue
                (input_dir / safe_name).write_bytes(content)

            command = [
                "docker", "run", "--rm", "--network", "none", "--memory", f"{memory_limit_mb}m",
                "--cpus", "1", "--read-only", "--pids-limit", "128", "--security-opt", "no-new-privileges",
                "--tmpfs", "/tmp:rw,noexec,nosuid,size=128m",
                "--mount", f"type=bind,src={run_dir.resolve()},dst=/workspace/run,readonly",
                "--mount", f"type=bind,src={input_dir.resolve()},dst=/workspace/input,readonly",
                "--mount", f"type=bind,src={output_dir.resolve()},dst=/workspace/output",
                settings.sandbox_image,
            ]
            try:
                completed = subprocess.run(command, capture_output=True, text=True, timeout=timeout_seconds, check=False)
            except subprocess.TimeoutExpired as error:
                return SandboxResult(stdout=error.stdout or "", stderr=error.stderr or "", timed_out=True, error="Sandbox execution timed out.")
            outputs = {
                path.name: path.read_bytes()
                for path in output_dir.iterdir()
                if path.is_file() and path.stat().st_size <= 10 * 1024 * 1024
            }
            return SandboxResult(
                stdout=completed.stdout[-100_000:], stderr=completed.stderr[-100_000:],
                exit_code=completed.returncode, output_files=outputs,
                error=None if completed.returncode == 0 else "Sandboxed code exited with an error.",
            )
    except FileNotFoundError:
        return SandboxResult(error="Docker is not installed or is not available on PATH.")
    except OSError as error:
        return SandboxResult(error=f"Sandbox could not start: {error}")
