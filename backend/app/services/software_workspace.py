from __future__ import annotations

import ast
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable


MAX_FILE_SECONDS = 120
MAX_SUITE_SECONDS = 600
MAX_OUTPUT_CHARS = 6000


@dataclass(frozen=True)
class SyntaxResult:
    valid: bool
    tool: str
    diagnostics: list[str]


def safe_relative_path(filename: str) -> str:
    normalized = filename.replace("\\", "/").strip()
    path = PurePosixPath(normalized)
    if not normalized or path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Unsafe generated artifact path: {filename or 'missing'}")
    return str(path)


def content_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def looks_truncated(content: str) -> bool:
    text = content.rstrip()
    if not text or any(marker in text for marker in ("...", "…", "TODO: implement", "<code here>")):
        return True
    pairs = {"(": ")", "[": "]", "{": "}"}
    stack: list[str] = []
    quote: str | None = None
    escaped = False
    for char in text:
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in {"'", '"', "`"}:
            quote = char
        elif char in pairs:
            stack.append(pairs[char])
        elif char in pairs.values():
            if not stack or stack.pop() != char:
                return True
    return bool(stack or quote)


def validate_syntax(filename: str, content: str, language: str) -> SyntaxResult:
    if looks_truncated(content):
        return SyntaxResult(False, "structural-check", ["Output appears truncated or has unbalanced delimiters."])
    normalized = language.lower().replace("typescript", "ts").replace("javascript", "js")
    suffix = Path(filename).suffix.lower()
    if normalized == "python" or suffix == ".py":
        try:
            ast.parse(content, filename=filename)
        except SyntaxError as error:
            return SyntaxResult(False, "ast.parse", [f"{error.msg} at line {error.lineno}, column {error.offset}."])
        return SyntaxResult(True, "ast.parse", [])
    command_by_language = {
        "js": ("node", lambda path, root: ["node", "--check", str(path)]),
        "ts": ("tsc", lambda path, root: ["tsc", "--noEmit", "--skipLibCheck", str(path)]),
        "go": ("gofmt", lambda path, root: ["gofmt", "-e", str(path)]),
        "java": ("javac", lambda path, root: ["javac", "-d", str(root / "classes"), str(path)]),
        "cs": ("csc", lambda path, root: ["csc", "/nologo", "/target:library", f"/out:{root / 'artifact.dll'}", str(path)]),
        "csharp": ("csc", lambda path, root: ["csc", "/nologo", "/target:library", f"/out:{root / 'artifact.dll'}", str(path)]),
        "rust": ("rustc", lambda path, root: ["rustc", "--emit", "metadata", "-o", str(root / "artifact.rmeta"), str(path)]),
        "php": ("php", lambda path, root: ["php", "-l", str(path)]),
        "ruby": ("ruby", lambda path, root: ["ruby", "-c", str(path)]),
        "kotlin": ("kotlinc", lambda path, root: ["kotlinc", str(path), "-d", str(root / "artifact.jar")]),
        "swift": ("swiftc", lambda path, root: ["swiftc", "-parse", str(path)]),
    }
    aliases = {".js": "js", ".jsx": "js", ".ts": "ts", ".tsx": "ts", ".go": "go", ".java": "java", ".cs": "cs", ".rs": "rust", ".php": "php", ".rb": "ruby", ".kt": "kotlin", ".swift": "swift"}
    selected = normalized if normalized in command_by_language else aliases.get(suffix)
    if selected not in command_by_language:
        return SyntaxResult(False, "unavailable", [f"No Stage 1 syntax validator is configured for language `{language}`."])
    executable, builder = command_by_language[selected]
    if shutil.which(executable) is None:
        return SyntaxResult(False, executable, [f"Required syntax validator `{executable}` is not installed on the backend host."])
    with tempfile.TemporaryDirectory(prefix="orchestai-parse-") as root_value:
        root = Path(root_value)
        path = root / Path(filename).name
        path.write_text(content, encoding="utf-8")
        (root / "classes").mkdir(exist_ok=True)
        try:
            completed = subprocess.run(builder(path, root), cwd=root, capture_output=True, text=True, timeout=30, shell=False)
        except (OSError, subprocess.TimeoutExpired) as error:
            return SyntaxResult(False, executable, [f"Syntax validation could not complete: {error}"])
        output = "\n".join(part for part in (completed.stdout, completed.stderr) if part).strip()
        return SyntaxResult(completed.returncode == 0, executable, [] if completed.returncode == 0 else [output[-3000:] or "Syntax validator rejected the file."])


def validate_files(files: list[dict]) -> tuple[bool, list[dict]]:
    results = []
    for item in files:
        filename = safe_relative_path(str(item.get("filename") or ""))
        result = validate_syntax(filename, str(item.get("code") or ""), str(item.get("language") or "text"))
        results.append({"filename": filename, "valid": result.valid, "tool": result.tool, "diagnostics": result.diagnostics})
    return all(item["valid"] for item in results), results


def _sitecustomize() -> str:
    return """import os, socket
for key in list(os.environ):
    if any(token in key.upper() for token in ('AWS_', 'AZURE_', 'GOOGLE_', 'TOKEN', 'SECRET', 'API_KEY', 'PASSWORD')):
        os.environ.pop(key, None)
class _BlockedSocket(socket.socket):
    def connect(self, *args, **kwargs):
        raise RuntimeError('Network access is disabled in the OrchestAI test workspace')
    def connect_ex(self, *args, **kwargs):
        raise RuntimeError('Network access is disabled in the OrchestAI test workspace')
socket.socket = _BlockedSocket
socket.create_connection = lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError('Network access is disabled'))
"""


def _unsafe_test_reason(files: list[dict]) -> str | None:
    raw_text = "\n".join(str(item.get("code") or "") for item in files)
    text = raw_text.lower()
    forbidden = ("subprocess.", "os.system(", "os.popen(", "shutil.rmtree(")
    match = next((token for token in forbidden if token in text), None)
    if match:
        return f"Generated tests contain disallowed operation `{match}`."
    if re.search(r"\b(?:akia[0-9a-z]{16}|aws_secret_access_key\s*=|api[_-]?key\s*=\s*['\"][^'\"]+|bearer\s+[a-z0-9._-]{16,})", text, re.IGNORECASE):
        return "Generated tests contain a credential or credential-shaped secret."
    live_service_skip = "requires live service" in text and "pytest.skip" in text
    urls = re.findall(r"https?://[^\s'\"`)]+", raw_text, re.IGNORECASE)
    unsafe_urls = [url for url in urls if not re.match(r"https?://(?:example\.(?:com|org|net)|[^/]+\.test)(?:/|$)", url, re.IGNORECASE)]
    if unsafe_urls and not live_service_skip:
        return f"Generated tests contain a real endpoint (`{unsafe_urls[0][:160]}`) without an explicit live-service skip."
    network_clients = ("requests.", "httpx.", "aiohttp.", "urllib.request", "urlopen(")
    mocking_tokens = ("responses", "respx", "mocktransport", "patch(", "monkeypatch", "unittest.mock")
    if any(token in text for token in network_clients) and not any(token in text for token in mocking_tokens) and not live_service_skip:
        return "Generated tests use a network client without an explicit mock or live-service skip."
    if ("boto3" in text or "botocore" in text) and not any(token in text for token in ("moto", "stubber", "patch(", "monkeypatch", "unittest.mock")):
        return "AWS-dependent tests do not use moto, Stubber, or an explicit mock."
    return None


def _one_line(value: str, limit: int = 500) -> str:
    text = re.sub(r"\s+", " ", value or "").strip()
    return text if len(text) <= limit else "…" + text[-(limit - 1):]


def external_import_blockers(tests: list[dict], source_files: list[dict]) -> list[str]:
    """Distinguish unavailable packages from broken generated local imports."""
    local = {PurePosixPath(str(f.get("filename", ""))).parts[0].removesuffix(".py") for f in source_files if f.get("filename")}
    missing = set()
    for test in tests:
        if test.get("status") != "error":
            continue
        for module in re.findall(r"ModuleNotFoundError: No module named ['\"]([^'\"]+)['\"]", test.get("message", "")):
            if module.split(".")[0] not in local:
                missing.add(module)
    return sorted(missing)


def execute_python_tests(
    source_files: list[dict],
    test_files: list[dict],
    *,
    per_file_seconds: int = MAX_FILE_SECONDS,
    suite_seconds: int = MAX_SUITE_SECONDS,
    event_callback: Callable[[str, dict], None] | None = None,
) -> dict:
    counts_zero = {"passed": 0, "failed": 0, "error": 0, "skipped": 0}
    if not test_files:
        return {"status": "proposed", "reason": "No executable test files were generated.", "tests": [], "files": [], "counts": counts_zero}
    if any(str(item.get("language") or "").lower() not in {"python", "py"} and Path(str(item.get("filename") or "")).suffix.lower() != ".py" for item in source_files + test_files):
        return {"status": "proposed", "reason": "Stage 1 subprocess execution currently supports Python files only.", "tests": [], "files": [], "counts": counts_zero}
    unsafe = _unsafe_test_reason(test_files)
    if unsafe:
        return {"status": "not_executed", "reason": f"Unsafe test content: {unsafe}", "tests": [], "files": [], "counts": counts_zero, "safety_status": "refused"}
    started = time.monotonic()
    all_tests: list[dict] = []
    file_results: list[dict] = []
    stdout_parts: list[str] = []
    stderr_parts: list[str] = []
    with tempfile.TemporaryDirectory(prefix="orchestai-software-") as root:
        workspace = Path(root)
        (workspace / "sitecustomize.py").write_text(_sitecustomize(), encoding="utf-8")
        for item in source_files + test_files:
            relative = safe_relative_path(str(item["filename"]))
            target = workspace.joinpath(*PurePosixPath(relative).parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(str(item["code"]), encoding="utf-8")
        minimal_env = {
            "PATH": os.environ.get("PATH", ""), "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
            "USERPROFILE": os.environ.get("USERPROFILE", ""), "LOCALAPPDATA": os.environ.get("LOCALAPPDATA", ""),
            "APPDATA": os.environ.get("APPDATA", ""),
            "TEMP": root, "TMP": root, "PYTHONPATH": root, "PYTHONDONTWRITEBYTECODE": "1",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "NO_PROXY": "*", "HTTP_PROXY": "", "HTTPS_PROXY": "",
        }
        for index, test_file in enumerate(test_files):
            filename = str(test_file["filename"])
            file_started = time.monotonic()
            remaining = max(1, suite_seconds) - (time.monotonic() - started)
            if remaining <= 0:
                test_result = {"name": filename, "status": "error", "message": "Total test-suite timeout exceeded.", "output_excerpt": "Total test-suite timeout exceeded."}
                all_tests.append(test_result)
                file_results.append({"filename": filename, "status": "error", "tests": [test_result], "stdout_excerpt": "", "stderr_excerpt": "", "duration_seconds": round(time.monotonic() - file_started, 3)})
                break
            xml_path = workspace / f"results-{index}.xml"
            command = [sys.executable, "-m", "pytest", "-q", str(test_file["filename"]), f"--junitxml={xml_path}"]
            try:
                completed = subprocess.run(command, cwd=workspace, env=minimal_env, capture_output=True, text=True, timeout=min(max(1, per_file_seconds), remaining), shell=False)
                stdout_parts.append(completed.stdout[-MAX_OUTPUT_CHARS:])
                stderr_parts.append(completed.stderr[-MAX_OUTPUT_CHARS:])
                current_tests: list[dict] = []
                if xml_path.exists():
                    tree = ET.parse(xml_path)
                    for case in tree.findall(".//testcase"):
                        failure = case.find("failure")
                        error = case.find("error")
                        skipped = case.find("skipped")
                        status = "failed" if failure is not None else "error" if error is not None else "skipped" if skipped is not None else "passed"
                        detail = failure if failure is not None else error if error is not None else skipped
                        message = (detail.text or detail.get("message") or "")[-2000:] if detail is not None else ""
                        excerpt = _one_line(message or ("Skipped by the generated test." if status == "skipped" else "Test passed."))
                        current_tests.append({"name": f"{case.get('classname', '')}::{case.get('name', '')}".strip(":"), "status": status, "message": message, "output_excerpt": excerpt})
                elif completed.returncode:
                    message = (completed.stderr or completed.stdout)[-2000:]
                    current_tests.append({"name": filename, "status": "error", "message": message, "output_excerpt": _one_line(message)})
                all_tests.extend(current_tests)
                file_status = "failed" if any(item["status"] in {"failed", "error"} for item in current_tests) else "executed"
                file_result = {"filename": filename, "status": file_status, "return_code": completed.returncode, "tests": current_tests, "stdout_excerpt": _one_line(completed.stdout), "stderr_excerpt": _one_line(completed.stderr), "duration_seconds": round(time.monotonic() - file_started, 3)}
            except subprocess.TimeoutExpired as error:
                message = f"Timed out after {min(max(1, per_file_seconds), int(remaining))} seconds."
                test_result = {"name": filename, "status": "error", "message": message, "output_excerpt": message}
                all_tests.append(test_result)
                stdout_parts.append((error.stdout or "")[-MAX_OUTPUT_CHARS:] if isinstance(error.stdout, str) else "")
                stderr_parts.append((error.stderr or "")[-MAX_OUTPUT_CHARS:] if isinstance(error.stderr, str) else "")
                file_result = {"filename": filename, "status": "error", "tests": [test_result], "stdout_excerpt": _one_line(error.stdout or "") if isinstance(error.stdout, str) else "", "stderr_excerpt": _one_line(error.stderr or "") if isinstance(error.stderr, str) else "", "duration_seconds": round(time.monotonic() - file_started, 3)}
            file_results.append(file_result)
            if event_callback:
                event_callback("test_file_finished", file_result)
    counts = {name: sum(1 for item in all_tests if item["status"] == name) for name in ("passed", "failed", "error", "skipped")}
    status = "executed" if counts["failed"] == 0 and counts["error"] == 0 and all_tests else "failed"
    missing = external_import_blockers(all_tests, source_files)
    reason = "Missing execution dependencies: " + ", ".join(missing) if missing else ""
    return {"status": status, "reason": reason, "repair_blocked": bool(missing), "missing_dependencies": missing, "tests": all_tests, "files": file_results, "counts": counts, "duration_seconds": round(time.monotonic() - started, 3), "stdout": "\n".join(stdout_parts)[-MAX_OUTPUT_CHARS:], "stderr": "\n".join(stderr_parts)[-MAX_OUTPUT_CHARS:]}


def complete_sentence(value: str) -> bool:
    text = value.strip()
    if not text or text.endswith((",", ":", ";", "-")):
        return False
    if re.search(r"\b(and|or|because|with|to|for|such as)$", text, re.IGNORECASE):
        return False
    return text.endswith((".", "!", "?", ")", "]", "`"))
