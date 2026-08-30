from __future__ import annotations

import ast
from pathlib import Path
import re
import sys

from app.services.migration import COMMON_THIRD_PARTY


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


def analyze_source_unit(files: list[dict[str, str]]) -> dict:
    """Build a conservative reference map for a coherent source unit of up to three files."""
    catalog = {Path(item["filename"]).stem: item for item in files}
    symbols = {stem: _python_symbols(item["code"]) if Path(item["filename"]).suffix.lower() == ".py" else set() for stem, item in catalog.items()}
    internal, external, inconsistencies = [], [], []

    for source in files:
        filename, code, suffix = source["filename"], source["code"], Path(source["filename"]).suffix.lower()
        if suffix == ".py":
            try:
                tree = ast.parse(code)
            except SyntaxError as error:
                inconsistencies.append({"source_file": filename, "target_file": filename, "reference": "syntax", "message": f"{filename} could not be parsed: {error.msg}."})
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    root = node.module.split(".")[0]
                    names = [alias.name for alias in node.names if alias.name != "*"]
                    if root in catalog:
                        internal.append({"source_file": filename, "target_file": catalog[root]["filename"], "references": names or [root]})
                        for name in names:
                            if name not in symbols[root]:
                                inconsistencies.append({"source_file": filename, "target_file": catalog[root]["filename"], "reference": name, "message": f"{filename} imports '{name}' from {catalog[root]['filename']}, but that symbol is not defined there."})
                    else:
                        category = "external library" if root in sys.stdlib_module_names or root in COMMON_THIRD_PARTY else "unuploaded local/module dependency"
                        external.append({"source_file": filename, "dependency": node.module, "category": category})
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        root = alias.name.split(".")[0]
                        if root in catalog:
                            internal.append({"source_file": filename, "target_file": catalog[root]["filename"], "references": [root]})
                        else:
                            category = "external library" if root in sys.stdlib_module_names or root in COMMON_THIRD_PARTY else "unuploaded local/module dependency"
                            external.append({"source_file": filename, "dependency": alias.name, "category": category})
        elif suffix in {".js", ".jsx", ".ts", ".tsx"}:
            for names, path in re.findall(r"import\s*\{([^}]+)\}\s*from\s*['\"](\.{1,2}/[^'\"]+)['\"]", code):
                target_stem = Path(path).stem
                refs = [item.strip().split(" as ")[0] for item in names.split(",") if item.strip()]
                if target_stem in catalog:
                    target = catalog[target_stem]
                    exported = set(re.findall(r"export\s+(?:async\s+)?(?:function|class|const|let|var)\s+(\w+)", target["code"]))
                    internal.append({"source_file": filename, "target_file": target["filename"], "references": refs})
                    for ref in refs:
                        if ref not in exported:
                            inconsistencies.append({"source_file": filename, "target_file": target["filename"], "reference": ref, "message": f"{filename} imports '{ref}' from {target['filename']}, but that export is not defined there."})
                else:
                    external.append({"source_file": filename, "dependency": path, "category": "unuploaded local/module dependency"})
            for package in re.findall(r"(?:from\s+|require\s*\(\s*)['\"]([^.'\"][^'\"]*)['\"]", code):
                external.append({"source_file": filename, "dependency": package, "category": "external library"})
        elif suffix == ".go":
            package_by_name = {match.group(1): item for item in files if (match := re.search(r"^\s*package\s+(\w+)", item["code"], re.MULTILINE))}
            for path in re.findall(r"['\"]([^'\"]+)['\"]", re.search(r"import\s*(?:\((.*?)\)|([^\n]+))", code, re.DOTALL).group(0) if re.search(r"import\s*(?:\((.*?)\)|([^\n]+))", code, re.DOTALL) else ""):
                package = path.rsplit("/", 1)[-1]
                if package in package_by_name:
                    target = package_by_name[package]
                    refs = re.findall(rf"\b{re.escape(package)}\.(\w+)", code)
                    defined = set(re.findall(r"^\s*(?:func|type|var|const)\s+(\w+)", target["code"], re.MULTILINE))
                    internal.append({"source_file": filename, "target_file": target["filename"], "references": refs or [package]})
                    for ref in refs:
                        if ref not in defined:
                            inconsistencies.append({"source_file": filename, "target_file": target["filename"], "reference": ref, "message": f"{filename} references '{package}.{ref}', but {target['filename']} does not define '{ref}'."})
                else:
                    external.append({"source_file": filename, "dependency": path, "category": "external or unuploaded package"})

    def unique(items: list[dict]) -> list[dict]:
        return list({repr(sorted(item.items())): item for item in items}.values())
    return {"files": [item["filename"] for item in files], "internal_dependencies": unique(internal), "external_dependencies": unique(external), "inconsistencies": unique(inconsistencies)}
