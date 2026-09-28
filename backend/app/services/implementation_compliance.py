from __future__ import annotations

import ast
from pathlib import Path
import re


PLACEHOLDER_WORDS = re.compile(r"\b(?:dummy|placeholder|not\s+implemented|todo\s*:?|mock\s+implementation)\b", re.IGNORECASE)
PLACEHOLDER_NAMES = re.compile(r"^(?:Dummy|Placeholder|Fake|Stub)(?:[A-Z_]|$)")
IMPORT_TIME_CALLS = {"boto3.client", "boto3.resource", "requests.Session", "httpx.Client", "load_models", "create_engine"}
MODEL_PATH_WORDS = re.compile(r"(?:model|infer|predict|score|load|transform|encoder|forest|classif)", re.IGNORECASE)
ENVIRONMENT_MUTATORS = {"os.putenv", "os.environ.setdefault", "os.environ.update", "os.environ.__setitem__"}


def _call_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = _call_name(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    return ""


def _issue(code: str, filename: str, line: int, description: str, severity: str = "high") -> dict:
    return {"code": code, "file": filename, "line": line, "description": description, "severity": severity}


def _is_broad_handler(handler: ast.ExceptHandler) -> bool:
    return handler.type is None or (isinstance(handler.type, ast.Name) and handler.type.id in {"Exception", "BaseException"})


def _is_constant_fallback(statement: ast.stmt) -> bool:
    value = None
    if isinstance(statement, (ast.Assign, ast.AnnAssign)):
        value = statement.value
    elif isinstance(statement, ast.Return):
        value = statement.value
    return isinstance(value, ast.Constant) or (isinstance(value, ast.UnaryOp) and isinstance(value.operand, ast.Constant))


def _contains_model_path(node: ast.AST) -> bool:
    names = [_call_name(item.func) for item in ast.walk(node) if isinstance(item, ast.Call)]
    names.extend(item.id for item in ast.walk(node) if isinstance(item, ast.Name))
    names.extend(item.attr for item in ast.walk(node) if isinstance(item, ast.Attribute))
    return any(MODEL_PATH_WORDS.search(name or "") for name in names)


def _environment_tampering(filename: str, tree: ast.AST) -> list[dict]:
    issues: list[dict] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _call_name(node.func) in ENVIRONMENT_MUTATORS:
            issues.append(_issue("environment_tampering", filename, node.lineno, "Generated deliverable code modifies process environment variables to alter runtime behavior."))
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(target, ast.Subscript) and _call_name(target.value) == "os.environ" for target in targets):
                issues.append(_issue("environment_tampering", filename, node.lineno, "Generated deliverable code assigns to os.environ."))
        if isinstance(node, ast.If):
            test_text = ast.unparse(node.test).lower()
            if any(marker in test_text for marker in ("sandbox", "workspace", "anyio_disable_socketpair")):
                issues.append(_issue("environment_tampering", filename, node.lineno, "Generated deliverable code conditions behavior on sandbox/workspace detection."))
    return issues


def _python_issues(filename: str, code: str) -> list[dict]:
    try:
        tree = ast.parse(code, filename=filename)
    except SyntaxError:
        return []  # Part 1 owns syntax failures.
    issues: list[dict] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and PLACEHOLDER_NAMES.search(node.name):
            issues.append(_issue("placeholder-name", filename, node.lineno, f"`{node.name}` is explicitly named as a dummy/fake/placeholder implementation."))
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            body = [item for item in node.body if not (isinstance(item, ast.Expr) and isinstance(item.value, ast.Constant) and isinstance(item.value.value, str))]
            if not body or all(isinstance(item, ast.Pass) for item in body):
                issues.append(_issue("empty-function", filename, node.lineno, f"`{node.name}` has no functional implementation."))
            if len(body) == 1 and isinstance(body[0], ast.Return) and isinstance(body[0].value, ast.Name):
                argument_names = {argument.arg for argument in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]}
                if body[0].value.id in argument_names:
                    issues.append(_issue("identity-placeholder", filename, node.lineno, f"`{node.name}` only returns its input and appears to be placeholder behavior."))
            for try_node in (item for item in ast.walk(node) if isinstance(item, ast.Try)):
                if not _contains_model_path(try_node):
                    continue
                for handler in try_node.handlers:
                    if _is_broad_handler(handler) and any(_is_constant_fallback(statement) for statement in handler.body):
                        issues.append(_issue("silent_model_fallback", filename, handler.lineno, "A broad exception handler in a model/inference path replaces failure with a constant/default result."))
        if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call) and _call_name(node.exc.func) == "NotImplementedError":
            issues.append(_issue("not-implemented", filename, node.lineno, "The shipped source raises NotImplementedError."))
    issues.extend(_environment_tampering(filename, tree))
    for statement in tree.body:
        value = statement.value if isinstance(statement, (ast.Assign, ast.AnnAssign, ast.Expr)) else None
        if isinstance(value, ast.Call) and _call_name(value.func) in IMPORT_TIME_CALLS:
            issues.append(_issue("import-side-effect", filename, statement.lineno, f"`{_call_name(value.func)}` runs during module import; move it behind a factory, dependency injection, or application lifecycle hook."))
    return issues


def inspect_implementation(files: list[dict]) -> list[dict]:
    issues: list[dict] = []
    seen: set[tuple[str, str, int]] = set()
    for item in files:
        filename = str(item.get("filename") or "artifact")
        code = str(item.get("code") or "")
        suffix = Path(filename).suffix.lower()
        for match in PLACEHOLDER_WORDS.finditer(code):
            line = code.count("\n", 0, match.start()) + 1
            issue = _issue("placeholder-text", filename, line, f"Placeholder marker `{match.group(0)}` appears in shipped source.")
            key = (issue["code"], filename, line)
            if key not in seen:
                seen.add(key); issues.append(issue)
        if str(item.get("language") or "").lower() in {"python", "py"} or suffix == ".py":
            for issue in _python_issues(filename, code):
                key = (issue["code"], filename, issue["line"])
                if key not in seen:
                    seen.add(key); issues.append(issue)
    return issues


def inspect_test_integrity(source_files: list[dict], test_files: list[dict]) -> list[dict]:
    """Detect a provably detached Stubber/client fixture that never reaches the SUT."""
    source_clients: list[tuple[str, str]] = []
    for item in source_files:
        if Path(str(item.get("filename") or "")).suffix.lower() != ".py":
            continue
        try:
            tree = ast.parse(str(item.get("code") or ""))
        except SyntaxError:
            continue
        for statement in tree.body:
            if isinstance(statement, (ast.Assign, ast.AnnAssign)) and isinstance(statement.value, ast.Call) and _call_name(statement.value.func) in {"boto3.client", "boto3.resource"}:
                targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
                source_clients.extend((str(item.get("filename")), target.id) for target in targets if isinstance(target, ast.Name))
    if not source_clients:
        return []

    issues: list[dict] = []
    for item in test_files:
        filename, code = str(item.get("filename") or "test"), str(item.get("code") or "")
        if Path(filename).suffix.lower() != ".py":
            continue
        try:
            tree = ast.parse(code)
        except SyntaxError:
            continue
        client_names = {
            target.id
            for node in ast.walk(tree) if isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(node.value, ast.Call) and _call_name(node.value.func) in {"boto3.client", "boto3.resource"}
            for target in (node.targets if isinstance(node, ast.Assign) else [node.target]) if isinstance(target, ast.Name)
        }
        stubbed = {
            node.args[0].id for node in ast.walk(tree)
            if isinstance(node, ast.Call) and _call_name(node.func).endswith("Stubber") and node.args and isinstance(node.args[0], ast.Name)
        } & client_names
        patched_targets = {
            constant.value for node in ast.walk(tree) if isinstance(node, ast.Call) and "patch" in _call_name(node.func).lower()
            for constant in node.args[:1] if isinstance(constant, ast.Constant) and isinstance(constant.value, str)
        }
        passed_to_sut = {
            arg.id for node in ast.walk(tree) if isinstance(node, ast.Call) and not _call_name(node.func).endswith("Stubber")
            for arg in [*node.args, *[keyword.value for keyword in node.keywords]] if isinstance(arg, ast.Name)
        }
        for name in sorted(stubbed - passed_to_sut):
            if not any(target.endswith(f".{source_name}") for target in patched_targets for _, source_name in source_clients):
                issues.append(_issue("unused_test_stub", filename, 1, f"Fixture stubs `{name}`, an unused instance; the test does not replace or inject the client actually referenced by the SUT."))
    return issues


def apply_verification_coverage(requirements: list[dict], test_cases: list[dict], execution: dict) -> list[dict]:
    """Attach deterministic executed/skipped-only/none coverage to requirement rows."""
    def tokens(value: str) -> set[str]:
        ignored = {"the", "and", "for", "with", "from", "that", "this", "must", "should", "real", "implementation"}
        return {part for part in re.findall(r"[a-z0-9_]+", value.lower()) if len(part) > 2 and part not in ignored}

    results = execution.get("tests", []) if isinstance(execution, dict) else []
    updated: list[dict] = []
    for row in requirements:
        requirement_tokens = tokens(str(row.get("requirement") or ""))
        matching_cases = [case for case in test_cases if requirement_tokens & tokens(" ".join(str(case.get(key) or "") for key in ("name", "scenario", "expected_result")))]
        case_tokens = set().union(*(tokens(str(case.get("name") or "")) for case in matching_cases)) if matching_cases else set()
        matching_results = [result for result in results if case_tokens & tokens(str(result.get("name") or ""))]
        statuses = {str(result.get("status") or "").lower() for result in matching_results}
        verification = "executed" if statuses & {"passed", "failed", "error"} else "skipped-only" if statuses and statuses <= {"skipped"} else "none"
        copy = {**row, "verification": verification}
        if verification != "executed":
            copy["status"] = "missing"
            reason = "only matching tests were skipped" if verification == "skipped-only" else "no executed test covers this requirement"
            copy["evidence"] = f"{str(copy.get('evidence') or '').rstrip()} Verification missing: {reason}.".strip()
        updated.append(copy)
    return updated
