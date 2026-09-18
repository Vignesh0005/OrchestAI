from __future__ import annotations

from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile


TOOLS = {"python": "python", "javascript": "node", "typescript": "tsc", "go": "go", "java": "javac", "csharp": "mcs", "rust": "rustc", "php": "php", "ruby": "ruby", "kotlin": "kotlinc", "swift": "swiftc"}


def command(language: str, root: Path, files: list[Path]) -> list[list[str]]:
    names = [str(path) for path in files]
    if language == "python": return [["python", "-m", "py_compile", *names]]
    if language == "javascript": return [["node", "--check", name] for name in names]
    if language == "typescript": return [["tsc", "--noEmit", "--target", "ES2022", "--moduleResolution", "node", "--jsx", "react-jsx", *names]]
    if language == "go": return [["go", "mod", "init", "validation.local/source"], ["go", "test", "./..."]]
    if language == "java": return [["javac", "-d", "/tmp/classes", *names]]
    if language == "csharp": return [["mcs", "-target:library", "-out:/tmp/validation.dll", *names]]
    if language == "rust":
        root_file = next((path for path in files if path.name in {"lib.rs", "main.rs"}), files[0])
        return [["rustc", "--crate-type", "lib", "--emit", "metadata", "-o", "/tmp/validation.rmeta", str(root_file)]]
    if language == "php": return [["php", "-l", name] for name in names]
    if language == "ruby": return [["ruby", "-c", name] for name in names]
    if language == "kotlin": return [["kotlinc", *names, "-d", "/tmp/validation.jar"]]
    if language == "swift": return [["swiftc", "-typecheck", *names]]
    return []


def main() -> None:
    language, source = sys.argv[1], Path(sys.argv[2])
    tool = TOOLS.get(language)
    if not tool or shutil.which(tool) is None:
        print(json.dumps({"status": "unavailable", "tool": tool, "diagnostics": [f"{tool or language} is not installed in the compiler image."]}))
        raise SystemExit(0)
    with tempfile.TemporaryDirectory(dir="/tmp") as workspace:
        root = Path(workspace) / "source"
        shutil.copytree(source, root)
        files = [path for path in root.iterdir() if path.is_file()]
        diagnostics: list[str] = []
        for args in command(language, root, files):
            completed = subprocess.run(args, cwd=root, capture_output=True, text=True, timeout=40, check=False)
            diagnostics.extend(line for line in (completed.stdout + "\n" + completed.stderr).splitlines() if line.strip())
            if completed.returncode != 0:
                print(json.dumps({"status": "failed", "tool": tool, "diagnostics": diagnostics[-50:]}))
                raise SystemExit(0)
    print(json.dumps({"status": "passed", "tool": tool, "diagnostics": diagnostics[-50:]}))


if __name__ == "__main__":
    main()
