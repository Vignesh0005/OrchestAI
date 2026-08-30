from types import SimpleNamespace

from app.services import execution
from app.services.migration import cross_file_notice, detect_local_imports


def _prior_outputs() -> list[dict]:
    return [
        {"agent_id": "migration-analysis", "data": {
            "summary": "Integer division semantics require attention.",
            "risk_points": [{"construct": "total / count", "risk": "Python 2 integer division differs from Python 3 true division.", "migration_approach": "Use // only when truncation is intended."}],
        }},
        {"agent_id": "code-migration", "data": {
            "summary": "Migrated.", "filename": "example.py", "language": "python", "dependencies": [],
            "code": "def average(total, count):\n    return total / count", "findings": [],
        }},
        {"agent_id": "behavior-comparison", "data": {
            "summary": "Manual verification is required.",
            "verification_points": [{"construct": "return total / count", "possible_difference": "The result may now be fractional.", "manual_verification": "Compare integer inputs against the Python 2 output."}],
        }},
    ]


def test_no_local_import_has_no_cross_file_notice() -> None:
    imports = detect_local_imports("example.py", "import json\nimport requests\n")
    assert imports == []
    assert cross_file_notice(imports) is None


def test_local_import_is_detected_and_reported() -> None:
    imports = detect_local_imports("example.py", "from utils import helper\n")
    assert imports == ["utils"]
    notice = cross_file_notice(imports)
    assert notice and "other local project files" in notice
    document = SimpleNamespace(structured_metadata={"cross_file_notice": notice})
    report = execution._migration_report_markdown(SimpleNamespace(title="Python migration"), "Migration complete.", _prior_outputs(), document)
    assert "depends on other local project files" in report
    assert "not executed or tested" in report


def test_integer_division_behavior_trap_reaches_report() -> None:
    document = SimpleNamespace(structured_metadata={"cross_file_notice": None})
    report = execution._migration_report_markdown(SimpleNamespace(title="Python migration"), "Migration complete.", _prior_outputs(), document)
    assert "Python 2 integer division differs" in report
    assert "result may now be fractional" in report
    assert "Compare integer inputs" in report
    assert "depends on other local project files" not in report


def test_go_import_block_detects_project_package_only() -> None:
    code = '''package main
import (
    "fmt"
    "myproject/utils"
    "github.com/public/library"
)'''
    assert detect_local_imports("main.go", code) == ["myproject/utils"]


def test_javascript_relative_import_is_local() -> None:
    code = "import helper from './utils/helper';\nimport React from 'react';"
    assert detect_local_imports("component.ts", code) == ["./utils/helper"]


def test_csharp_project_namespace_is_local_but_system_is_not() -> None:
    code = "using System;\nusing Microsoft.Extensions.Logging;\nusing MyCompany.Project.Services;"
    assert detect_local_imports("Service.cs", code) == ["MyCompany.Project.Services"]


def test_report_removes_contradictory_no_local_import_item() -> None:
    prior = _prior_outputs()
    prior[2]["data"]["verification_points"].append({
        "construct": "Local imports (none in this example)",
        "possible_difference": "No local imports were found.",
        "manual_verification": "None.",
    })
    document = SimpleNamespace(structured_metadata={
        "local_imports": ["myproject/utils"],
        "cross_file_notice": cross_file_notice(["myproject/utils"]),
    })
    report = execution._migration_report_markdown(SimpleNamespace(title="Go to Rust"), "Migration complete.", prior, document)
    assert "Local imports (none in this example)" not in report
    assert "Local project dependencies: myproject/utils" in report
