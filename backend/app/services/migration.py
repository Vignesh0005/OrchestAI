from __future__ import annotations

import ast
import re
import sys


COMMON_THIRD_PARTY = {
    "axios", "django", "express", "fastapi", "flask", "lodash", "matplotlib", "next", "numpy",
    "pandas", "pydantic", "pytest", "react", "requests", "sqlalchemy", "vue",
}
GO_STANDARD_ROOTS = {
    "archive", "bufio", "bytes", "cmp", "compress", "container", "context", "crypto", "database", "debug",
    "embed", "encoding", "errors", "expvar", "flag", "fmt", "go", "hash", "html", "image", "index", "io",
    "iter", "log", "maps", "math", "mime", "net", "os", "path", "plugin", "reflect", "regexp", "runtime",
    "slices", "sort", "strconv", "strings", "sync", "syscall", "testing", "text", "time", "unicode", "unsafe",
}
RUBY_STANDARD_ROOTS = {"date", "json", "logger", "net", "openssl", "pathname", "set", "stringio", "time", "uri", "yaml"}
RUST_EXTERNAL_ROOTS = {"anyhow", "chrono", "clap", "regex", "reqwest", "serde", "tokio", "tracing", "uuid"}
SWIFT_STANDARD_MODULES = {"Combine", "CoreData", "Darwin", "Foundation", "Swift", "SwiftUI", "UIKit", "XCTest"}


def _unknown_namespace(value: str, excluded_roots: set[str]) -> bool:
    root = re.split(r"[./:\\]", value.strip().lstrip("@"))[0]
    return bool(root and root.lower() not in {item.lower() for item in excluded_roots})


def detect_local_imports(filename: str, code: str) -> list[str]:
    """Conservatively detect sibling/project imports using language-specific syntax."""
    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    found: list[str] = []
    if suffix == "py":
        try:
            tree = ast.parse(code)
        except SyntaxError:
            tree = None
        if tree:
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    module, level = node.module or "", node.level
                    root = module.split(".")[0]
                    if level > 0 or (root and root not in sys.stdlib_module_names and root not in COMMON_THIRD_PARTY):
                        found.append(("." * level) + module)
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        root = alias.name.split(".")[0]
                        if root not in sys.stdlib_module_names and root not in COMMON_THIRD_PARTY:
                            found.append(alias.name)
    elif suffix in {"js", "jsx", "ts", "tsx", "mjs", "cjs"}:
        for pattern in (
            r"(?:from\s+|require\s*\(\s*)['\"](\.{1,2}/[^'\"]+)['\"]",
            r"import\s*\(\s*['\"](\.{1,2}/[^'\"]+)['\"]\s*\)",
        ):
            found.extend(re.findall(pattern, code))
    elif suffix == "go":
        imports = re.findall(r"(?:import\s+(?:[\w.]+\s+)?|^\s*(?:[\w.]+\s+)?)['\"]([^'\"]+)['\"]", code, re.MULTILINE)
        for item in imports:
            root = item.split("/")[0]
            if root not in GO_STANDARD_ROOTS and ("." not in root or root in {"internal", "pkg", "cmd"}):
                found.append(item)
    elif suffix == "rs":
        found.extend(re.findall(r"^\s*mod\s+([A-Za-z_]\w*)\s*;", code, re.MULTILINE))
        for item in re.findall(r"^\s*use\s+([^;]+);", code, re.MULTILINE):
            root = item.strip().split("::")[0]
            if root in {"crate", "self", "super"} or root not in {"std", "core", "alloc", *RUST_EXTERNAL_ROOTS}:
                found.append(item.strip())
    elif suffix in {"java", "kt"}:
        excluded = {"java", "javax", "jakarta", "android", "androidx", "kotlin", "kotlinx", "org.junit", "org.springframework", "com.google", "com.fasterxml"}
        for item in re.findall(r"^\s*import\s+(?:static\s+)?([\w.*]+)\s*;?", code, re.MULTILINE):
            if not any(item == prefix or item.startswith(prefix + ".") for prefix in excluded):
                found.append(item)
    elif suffix == "cs":
        excluded = {"System", "Microsoft", "Newtonsoft", "NUnit", "Xunit", "Moq", "Serilog"}
        for item in re.findall(r"^\s*(?:global\s+)?using\s+(?:static\s+)?([\w.]+)\s*;", code, re.MULTILINE):
            if _unknown_namespace(item, excluded):
                found.append(item)
    elif suffix == "php":
        found.extend(re.findall(r"\b(?:require|require_once|include|include_once)\s*\(?\s*['\"](\.{0,2}/?[^'\"]+)['\"]", code))
        excluded = {"DateTime", "Exception", "PDO", "Psr", "Symfony", "Illuminate", "GuzzleHttp"}
        for item in re.findall(r"^\s*use\s+([^;]+);", code, re.MULTILINE):
            if _unknown_namespace(item, excluded):
                found.append(item.strip())
    elif suffix == "rb":
        found.extend(re.findall(r"\brequire_relative\s*\(?\s*['\"]([^'\"]+)['\"]", code))
        for item in re.findall(r"\brequire\s*\(?\s*['\"]([^'\"]+)['\"]", code):
            root = item.split("/")[0]
            if item.startswith(("./", "../")) or ("/" in item and root not in RUBY_STANDARD_ROOTS):
                found.append(item)
    elif suffix == "swift":
        for item in re.findall(r"^\s*import\s+(?:class\s+|struct\s+|enum\s+|protocol\s+)?([A-Za-z_]\w*)", code, re.MULTILINE):
            if item not in SWIFT_STANDARD_MODULES:
                found.append(item)
    return list(dict.fromkeys(item for item in found if item))


def merge_local_dependencies(*groups: list[str] | tuple[str, ...] | None) -> list[str]:
    return list(dict.fromkeys(str(item).strip() for group in groups if group for item in group if str(item).strip()))


def cross_file_notice(local_imports: list[str]) -> str | None:
    if not local_imports:
        return None
    examples = ", ".join(local_imports[:4])
    return (
        f"This file imports other local project files ({examples}). This migration will only translate the current file — "
        "it will not update those imported files, and the migrated code's correctness cannot be fully guaranteed until those files are migrated too."
    )
