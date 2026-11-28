from app.services.execution import (
    _actionable_open_findings, _file_statuses, _limitations_from_file_statuses,
    _software_report_markdown, _validate_software_report_contract,
)
from app.services.software_findings import guarded_views, guard_views
from app.services.software_workspace import execute_python_tests, looks_truncated, validate_files


def test_missing_external_dependency_blocks_repairs_without_hiding_failure():
    result = execute_python_tests(
        [{"filename": "feature.py", "language": "python", "code": "import orchestai_missing_fixture_package\n"}],
        [{"filename": "test_feature.py", "language": "python", "code": "import feature\n\ndef test_feature():\n    assert True\n"}],
    )
    assert result["status"] == "failed"
    assert result["repair_blocked"] is True
    assert result["missing_dependencies"] == ["orchestai_missing_fixture_package"]
    assert "orchestai_missing_fixture_package" in result["tests"][0]["output_excerpt"]
    assert result["counts"]["passed"] == 0


def test_local_import_errors_are_repairable_and_traceback_tail_is_visible():
    from app.services.software_workspace import external_import_blockers, _one_line
    evidence = [{"status": "error", "message": "ModuleNotFoundError: No module named 'models.student'"}]
    assert external_import_blockers(evidence, [{"filename": "models.py"}]) == []
    assert _one_line("trace " * 200 + "ModuleNotFoundError: marshmallow_sqlalchemy").endswith("ModuleNotFoundError: marshmallow_sqlalchemy")


def test_python_artifacts_must_parse_and_not_be_truncated() -> None:
    valid, results = validate_files([{"filename": "feature.py", "language": "python", "code": "def add(a, b):\n    return a + b\n"}])
    assert valid
    assert results[0]["tool"] == "ast.parse"
    invalid, diagnostics = validate_files([{"filename": "broken.py", "language": "python", "code": "def add(a, b):\n    return (a + b\n"}])
    assert not invalid
    assert diagnostics[0]["diagnostics"]
    assert looks_truncated("value = [1, 2")


def test_python_tests_execute_and_return_per_test_evidence() -> None:
    result = execute_python_tests(
        [{"filename": "maths.py", "language": "python", "code": "def add(a, b):\n    return a + b\n"}],
        [{"filename": "test_maths.py", "language": "python", "code": "from maths import add\n\ndef test_add():\n    assert add(2, 3) == 5\n"}],
    )
    assert result["status"] == "executed"
    assert result["counts"]["passed"] == 1
    assert result["tests"][0]["status"] == "passed"
    assert result["tests"][0]["output_excerpt"] == "Test passed."
    assert result["files"][0]["filename"] == "test_maths.py"


def test_python_test_failure_is_not_relabelled_as_proposed() -> None:
    result = execute_python_tests(
        [{"filename": "maths.py", "language": "python", "code": "def add(a, b):\n    return a - b\n"}],
        [{"filename": "test_maths.py", "language": "python", "code": "from maths import add\n\ndef test_add():\n    assert add(2, 3) == 5\n"}],
    )
    assert result["status"] == "failed"
    assert result["counts"]["failed"] == 1


def test_unsafe_network_test_is_refused_before_execution() -> None:
    result = execute_python_tests(
        [{"filename": "feature.py", "language": "python", "code": "VALUE = 1\n"}],
        [{"filename": "test_live.py", "language": "python", "code": "import requests\n\ndef test_live():\n    assert requests.get('https://real-service.invalid/api').ok\n"}],
    )
    assert result["status"] == "not_executed"
    assert result["safety_status"] == "refused"
    assert "Unsafe test content" in result["reason"]


def test_anomaly_style_suite_executes_all_twelve_tests_and_emits_file_event() -> None:
    source = """from pathlib import Path

def load_values(path):
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)
    return [float(value) for value in path.read_text().split(',')]

def check_shape(rows, expected):
    if any(len(row) != expected for row in rows):
        raise ValueError('shape mismatch')
    return True

def fetch_s3(client, bucket, key):
    return client.get_object(Bucket=bucket, Key=key)['Body'].read()
"""
    tests = """from pathlib import Path
from unittest.mock import Mock
import pytest
from anomaly import check_shape, fetch_s3, load_values

def test_s3_reads_mock_body():
    body = Mock(); body.read.return_value = b'data'
    client = Mock(); client.get_object.return_value = {'Body': body}
    assert fetch_s3(client, 'bucket', 'key') == b'data'

def test_s3_passes_bucket():
    body = Mock(); body.read.return_value = b'x'
    client = Mock(); client.get_object.return_value = {'Body': body}
    fetch_s3(client, 'bucket', 'key')
    assert client.get_object.call_args.kwargs['Bucket'] == 'bucket'

def test_s3_passes_key():
    body = Mock(); body.read.return_value = b'x'
    client = Mock(); client.get_object.return_value = {'Body': body}
    fetch_s3(client, 'bucket', 'key')
    assert client.get_object.call_args.kwargs['Key'] == 'key'

def test_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError): load_values(tmp_path / 'missing.csv')

def test_empty_file(tmp_path):
    path = tmp_path / 'empty.csv'; path.write_text('')
    with pytest.raises(ValueError): load_values(path)

def test_single_value(tmp_path):
    path = tmp_path / 'one.csv'; path.write_text('1')
    assert load_values(path) == [1.0]

def test_multiple_values(tmp_path):
    path = tmp_path / 'many.csv'; path.write_text('1,2,3')
    assert load_values(path) == [1.0, 2.0, 3.0]

def test_invalid_value(tmp_path):
    path = tmp_path / 'bad.csv'; path.write_text('x')
    with pytest.raises(ValueError): load_values(path)

def test_shape_matches(): assert check_shape([[1, 2], [3, 4]], 2)
def test_shape_short_row():
    with pytest.raises(ValueError): check_shape([[1], [2, 3]], 2)
def test_shape_long_row():
    with pytest.raises(ValueError): check_shape([[1, 2, 3]], 2)
def test_shape_empty_rows(): assert check_shape([], 2)
"""
    events = []
    result = execute_python_tests(
        [{"filename": "anomaly.py", "language": "python", "code": source}],
        [{"filename": "test_anomaly.py", "language": "python", "code": tests}],
        event_callback=lambda event_type, payload: events.append((event_type, payload)),
    )
    assert result["status"] == "executed"
    assert result["counts"] == {"passed": 12, "failed": 0, "error": 0, "skipped": 0}
    assert len(result["tests"]) == 12
    assert events[0][0] == "test_file_finished"
    assert len(events[0][1]["tests"]) == 12


def test_failed_execution_never_downgrades_to_proposed_and_drives_limitations() -> None:
    statuses = _file_statuses([{"filename": "anomaly.py"}], {
        "status": "failed",
        "counts": {"passed": 11, "failed": 1, "error": 0, "skipped": 0},
        "tests": [{"name": "test_s3_mock", "status": "failed", "message": "network call was not mocked"}],
    })
    assert statuses[0]["status"] == "FAILED"
    assert "tests ran, 1 failing" in statuses[0]["failure_summary"]
    limitations = _limitations_from_file_statuses(statuses)
    assert limitations == ["FAILED — `anomaly.py`: tests ran, 1 failing: test_s3_mock."]


def test_proposed_status_requires_and_renders_non_execution_reason() -> None:
    statuses = _file_statuses([{"filename": "client.py"}], {
        "status": "not_executed", "reason": "Unsafe test content: unmocked HTTP client.", "counts": {},
    })
    assert statuses[0]["status"] == "PROPOSED"
    assert "Unsafe test content" in _limitations_from_file_statuses(statuses)[0]


def test_fix_loop_selects_only_open_actionable_findings() -> None:
    findings = [
        {"id": "scaler", "severity": "error", "status": "still_open"},
        {"id": "pca", "severity": "warning", "status": "still_open"},
        {"id": "runtime", "severity": "info", "status": "still_open"},
        {"id": "resolved", "severity": "error", "status": "fixed_by_regeneration"},
    ]
    assert [item["id"] for item in _actionable_open_findings(findings)] == ["scaler", "pca"]


def test_consistency_findings_are_merged_and_report_contradictions_fail() -> None:
    merged = [
        {"id": "scaler", "kind": "cross_file", "severity": "error", "files": ["model.py", "run.py"], "description": "scaler.mean_ does not match scaler_mean.", "status": "still_open"},
        {"id": "pca-components", "kind": "dependency", "severity": "error", "files": ["model.py", "run.py"], "description": "pca_components does not match pca_components_.", "status": "still_open"},
        {"id": "pca-explained", "kind": "dependency", "severity": "error", "files": ["model.py", "run.py"], "description": "pca_explained does not match pca_explained_variance_.", "status": "fixed_by_regeneration"},
    ]
    views, revised = guarded_views(merged)
    assert not revised
    guard_views(merged, views)
    assert sum(len(items) for items in views.values()) == len(merged)
    assert {item["id"] for items in views.values() for item in items} == {"scaler", "pca-components", "pca-explained"}
    try:
        _validate_software_report_contract({
            "design_decisions": ["Use one shared serialized schema."],
            "consistency_findings": merged,
            "summary": "No cross-file references or unresolved inconsistencies were detected.",
        })
    except ValueError as error:
        assert "contradicts" in str(error)
    else:
        raise AssertionError("Contradictory report sections must fail the quality gate.")


def test_report_accepts_multiple_distinct_merged_findings() -> None:
    merged = [{
        "id": f"finding-{index}", "kind": "dependency", "severity": "info",
        "files": [f"module_{index}.py"], "description": f"Dependency assumption {index}.",
        "status": "still_open",
    } for index in range(17)]
    _validate_software_report_contract({
        "design_decisions": ["Use explicit dependency boundaries."],
        "consistency_findings": merged,
        "summary": "The merged dependency registry is preserved.",
    })


def test_contradictory_views_use_exactly_one_automatic_revision() -> None:
    findings = [{"id": "f1", "kind": "cross_file", "severity": "error", "files": ["a.py", "b.py"], "description": "Interface mismatch.", "status": "still_open"}]
    contradictory = {"cross_file": [], "dependency": [findings[0]]}
    views, revised = guarded_views(findings, contradictory)
    assert revised
    assert views == {"cross_file": findings, "dependency": []}


def test_anomaly_findings_render_once_with_final_status_and_no_false_empty_view() -> None:
    findings = [
        {"id": "scaler", "kind": "cross_file", "severity": "error", "files": ["model.py", "run.py"], "description": "scaler.mean_ does not match scaler_mean.", "status": "still_open"},
        {"id": "components", "kind": "dependency", "severity": "error", "files": ["model.py", "run.py"], "description": "pca_components does not match pca_components_.", "status": "still_open"},
        {"id": "explained", "kind": "dependency", "severity": "error", "files": ["model.py", "run.py"], "description": "pca_explained mismatch was removed.", "status": "fixed_by_regeneration"},
    ]
    views, _ = guarded_views(findings)
    report = _software_report_markdown({
        "title": "Anomaly detection", "summary": "Verified advisory.", "design_decisions": ["Use one artifact schema."],
        "implementation": {"files": [{"filename": "model.py", "language": "python", "dependencies": [], "code": "VALUE = 1\n", "parse_status": "passed"}]},
        "test_execution": {"status": "executed", "counts": {"passed": 1, "failed": 0, "error": 0, "skipped": 0}, "tests": []},
        "finding_views": views, "edge_cases": [], "test_cases": [], "coverage_gaps": [],
        "review_summary": "No additional review finding.", "review_findings": [], "documentation": {}, "limitations": [],
    })
    for finding in findings:
        assert report.count(finding["description"]) == 1
        assert finding["status"] in report
    assert "No issues found." not in report
