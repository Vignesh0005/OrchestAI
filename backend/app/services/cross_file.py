from __future__ import annotations

import ast
from pathlib import Path, PurePosixPath
import re
import sys

from app.services.migration import COMMON_THIRD_PARTY

JS_SUFFIXES = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}


def _python_symbols(code: str) -> set[str]:
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return set()
    symbols = {node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            symbols.update(target.id for target in targets if isinstance(target, ast.Name))
    return symbols


def _internal(output: list[dict], source: str, target: str, refs: list[str]) -> None:
    output.append({"source_file": source, "target_file": target, "references": refs or [Path(target).stem]})


def _missing(output: list[dict], source: str, target: str, ref: str, kind: str = "symbol") -> None:
    output.append({"source_file": source, "target_file": target, "reference": ref, "message": f"{source} references '{ref}' from {target}, but that {kind} is not defined there."})


def _unique(items: list[dict]) -> list[dict]:
    return list({repr(sorted(item.items())): item for item in items}.values())


def _relative_target(source: str, specifier: str, files: list[dict[str, str]]) -> dict[str, str] | None:
    path = PurePosixPath(source.replace("\\", "/")).parent.joinpath(specifier)
    parts: list[str] = []
    for part in path.parts:
        if part == "..":
            if parts:
                parts.pop()
        elif part not in {".", "/"}:
            parts.append(part)
    normalized = "/".join(parts)
    candidates = {normalized, re.sub(r"\.[^.\/]+$", "", normalized), f"{normalized}/index"}
    for item in files:
        filename = item["filename"].replace("\\", "/")
        if filename in candidates or re.sub(r"\.[^.\/]+$", "", filename) in candidates:
            return item
    matches = [item for item in files if Path(item["filename"]).stem == Path(normalized).stem]
    return matches[0] if len(matches) == 1 else None


def _js_exports(code: str) -> tuple[set[str], bool]:
    named = set(re.findall(r"\bexport\s+(?:declare\s+)?(?:async\s+)?(?:function|class|interface|type|enum|const|let|var)\s+(\w+)", code))
    for group in re.findall(r"\bexport\s*\{([^}]+)\}", code):
        for item in group.split(","):
            parts = re.split(r"\s+as\s+", item.strip())
            if parts and parts[0]:
                named.add(parts[-1].strip())
    return named, bool(re.search(r"\bexport\s+default\b|\bmodule\.exports\s*=", code))


def _analyze_javascript(files, internal, external, inconsistencies) -> None:
    for source in [item for item in files if Path(item["filename"]).suffix.lower() in JS_SUFFIXES]:
        filename, code = source["filename"], source["code"]
        pattern = r"\bimport\s+(.*?)\s+from\s*['\"]([^'\"]+)['\"]|\bimport\s*['\"]([^'\"]+)['\"]|\brequire\s*\(\s*['\"]([^'\"]+)['\"]\s*\)"
        for match in re.finditer(pattern, code, re.DOTALL):
            clause, path = (match.group(1) or "").strip(), match.group(2) or match.group(3) or match.group(4)
            if not path.startswith("."):
                external.append({"source_file": filename, "dependency": path, "category": "external library"})
                continue
            target = _relative_target(filename, path, files)
            if not target:
                external.append({"source_file": filename, "dependency": path, "category": "unuploaded local/module dependency"})
                continue
            refs: list[str] = []
            if clause and not clause.startswith(("{", "*")):
                refs.append("default")
            named = re.search(r"\{([^}]+)\}", clause)
            if named:
                refs.extend(re.split(r"\s+as\s+", item.strip())[0] for item in named.group(1).split(",") if item.strip())
            if clause.startswith("*"):
                refs.append("*")
            exports, has_default = _js_exports(target["code"])
            _internal(internal, filename, target["filename"], refs)
            for ref in refs:
                if (ref == "default" and not has_default) or (ref not in {"default", "*"} and ref not in exports):
                    _missing(inconsistencies, filename, target["filename"], ref, "export")


def _go_symbols(code: str) -> set[str]:
    return set(re.findall(r"(?m)^\s*(?:func(?:\s+\([^)]*\))?|type|var|const)\s+(\w+)", code))


def _analyze_go(files, internal, external, inconsistencies) -> None:
    units = [item for item in files if Path(item["filename"]).suffix.lower() == ".go"]
    packages = {item["filename"]: (match.group(1) if (match := re.search(r"(?m)^\s*package\s+(\w+)", item["code"])) else None) for item in units}
    declared: dict[str, list[str]] = {}
    for item in units:
        for symbol in _go_symbols(item["code"]):
            declared.setdefault(symbol, []).append(item["filename"])
    for symbol, owners in declared.items():
        if len(owners) > 1:
            inconsistencies.append({"source_file": owners[1], "target_file": owners[0], "reference": symbol, "message": f"Go symbol '{symbol}' is declared in multiple uploaded files."})
    if len({value for value in packages.values() if value}) > 1:
        for filename, package in packages.items():
            inconsistencies.append({"source_file": filename, "target_file": filename, "reference": package or "package", "message": "Uploaded Go files declare different packages and cannot form one package."})
    for source in units:
        for symbol, owners in declared.items():
            owner = next((name for name in owners if name != source["filename"]), None)
            if owner and re.search(rf"\b{re.escape(symbol)}\s*\(", source["code"]):
                _internal(internal, source["filename"], owner, [symbol])
        for path in re.findall(r"['\"]([^'\"]+)['\"]", source["code"]):
            external.append({"source_file": source["filename"], "dependency": path, "category": "external or standard package"})


LANGUAGE_RULES = {
    ".java": (r"\b(?:class|interface|enum|record)\s+(\w+)", r"(?m)^\s*import\s+(?:static\s+)?([\w.]+)"),
    ".cs": (r"\b(?:class|interface|enum|record|struct)\s+(\w+)", r"(?m)^\s*using\s+([\w.]+)"),
    ".kt": (r"\b(?:class|interface|object|enum\s+class|data\s+class)\s+(\w+)", r"(?m)^\s*import\s+([\w.]+)"),
    ".php": (r"\b(?:class|interface|trait|enum|function)\s+(\w+)", r"(?m)^\s*use\s+([\\\w]+)"),
    ".rb": (r"(?m)^\s*(?:class|module|def)\s+(\w+[!?=]?)", r"\brequire_relative\s+['\"]([^'\"]+)"),
    ".swift": (r"\b(?:class|struct|enum|protocol|actor|func)\s+(\w+)", r"(?m)^\s*import\s+(\w+)"),
}


def _analyze_rule_language(files, suffix, rules, internal, external) -> None:
    units = [item for item in files if Path(item["filename"]).suffix.lower() == suffix]
    symbols = {item["filename"]: set(re.findall(rules[0], item["code"])) for item in units}
    for source in units:
        for dependency in re.findall(rules[1], source["code"]):
            target = _relative_target(source["filename"], dependency, files) if suffix == ".rb" else next((item for item in units if re.split(r"[.\\]", dependency)[-1] in symbols[item["filename"]]), None)
            if target:
                _internal(internal, source["filename"], target["filename"], [re.split(r"[.\\]", dependency)[-1]])
            else:
                external.append({"source_file": source["filename"], "dependency": dependency, "category": "external or unuploaded package/module"})
        for target in units:
            if target is source:
                continue
            refs = [symbol for symbol in symbols[target["filename"]] if re.search(rf"\b{re.escape(symbol)}\b", source["code"])]
            if refs:
                _internal(internal, source["filename"], target["filename"], refs)


def _analyze_rust(files, internal, external, inconsistencies) -> None:
    units = [item for item in files if Path(item["filename"]).suffix.lower() == ".rs"]
    symbols = {item["filename"]: set(re.findall(r"\b(?:pub\s+)?(?:async\s+)?(?:fn|struct|enum|trait|type|const|static)\s+(\w+)", item["code"])) for item in units}
    for source in units:
        for module in re.findall(r"(?m)^\s*(?:pub\s+)?mod\s+(\w+)\s*;", source["code"]):
            target = next((item for item in units if Path(item["filename"]).stem == module), None)
            if target:
                _internal(internal, source["filename"], target["filename"], [module])
            else:
                external.append({"source_file": source["filename"], "dependency": module, "category": "unuploaded local module"})
        for module, grouped, single in re.findall(r"use\s+crate::(\w+)::(?:\{([^}]+)\}|(\w+))", source["code"]):
            refs = [item.strip() for item in (grouped or single).split(",") if item.strip()]
            target = next((item for item in units if Path(item["filename"]).stem == module), None)
            if target:
                _internal(internal, source["filename"], target["filename"], refs)
                for ref in refs:
                    if ref not in symbols[target["filename"]]:
                        _missing(inconsistencies, source["filename"], target["filename"], ref)


def analyze_source_unit(files: list[dict[str, str]]) -> dict:
    """Build a conservative cross-file reference map for supported source languages."""
    catalog = {Path(item["filename"]).stem: item for item in files}
    symbols = {stem: _python_symbols(item["code"]) if Path(item["filename"]).suffix.lower() == ".py" else set() for stem, item in catalog.items()}
    internal: list[dict] = []
    external: list[dict] = []
    inconsistencies: list[dict] = []
    for source in [item for item in files if Path(item["filename"]).suffix.lower() == ".py"]:
        try:
            tree = ast.parse(source["code"])
        except SyntaxError as error:
            inconsistencies.append({"source_file": source["filename"], "target_file": source["filename"], "reference": "syntax", "message": f"{source['filename']} could not be parsed: {error.msg}."})
            continue
        for node in ast.walk(tree):
            entries = [(node.module, [alias.name for alias in node.names if alias.name != "*"])] if isinstance(node, ast.ImportFrom) and node.module else [(alias.name, []) for alias in node.names] if isinstance(node, ast.Import) else []
            for module, names in entries:
                root = module.split(".")[0]
                if root in catalog:
                    _internal(internal, source["filename"], catalog[root]["filename"], names or [root])
                    for name in names:
                        if name not in symbols[root]:
                            _missing(inconsistencies, source["filename"], catalog[root]["filename"], name)
                else:
                    category = "external library" if root in sys.stdlib_module_names or root in COMMON_THIRD_PARTY else "unuploaded local/module dependency"
                    external.append({"source_file": source["filename"], "dependency": module, "category": category})
    _analyze_javascript(files, internal, external, inconsistencies)
    _analyze_go(files, internal, external, inconsistencies)
    for suffix, rules in LANGUAGE_RULES.items():
        _analyze_rule_language(files, suffix, rules, internal, external)
    _analyze_rust(files, internal, external, inconsistencies)
    return {"files": [item["filename"] for item in files], "internal_dependencies": _unique(internal), "external_dependencies": _unique(external), "inconsistencies": _unique(inconsistencies)}
