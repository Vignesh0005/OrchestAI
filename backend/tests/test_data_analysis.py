from io import BytesIO

from openpyxl import Workbook

from app.routers.documents import parse_dataset
from app.services import execution
from app.services.sandbox import SandboxResult


def test_csv_dataset_is_profiled_from_real_rows() -> None:
    profile = parse_dataset(".csv", b"region,revenue,date\nNorth,10,2026-01-01\nSouth,20,2026-01-02\n")
    assert profile["row_count"] == 2
    assert profile["column_count"] == 3
    assert [column["name"] for column in profile["columns"]] == ["region", "revenue", "date"]


def test_xlsx_dataset_is_profiled_from_real_cells() -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["region", "revenue"])
    sheet.append(["North", 10])
    output = BytesIO()
    workbook.save(output)
    profile = parse_dataset(".xlsx", output.getvalue())
    assert profile["row_count"] == 1
    assert profile["columns"][1]["inferred_type"] == "numeric"


def test_analysis_report_never_guesses_after_sandbox_failure() -> None:
    task = type("Task", (), {"title": "Known totals", "prompt": "Show a chart"})()
    prior = [
        {"agent_id": "computation", "data": {"execution": {"exit_code": 1, "stderr": "bad column", "error": "Sandboxed code exited with an error.", "output_files": []}}},
        {"agent_id": "insight-generation", "data": {"summary": "No numerical interpretation was generated.", "findings": []}},
    ]
    content, structured = execution._analysis_report(task, prior)
    assert "Could not be computed" in content
    assert "Chart requested but not included" in content
    assert structured["sandbox_artifacts"] == []


def test_sandbox_payload_preserves_real_stdout_and_chart() -> None:
    payload = execution._sandbox_payload(SandboxResult(stdout="total=30", exit_code=0, output_files={"chart.png": b"png"}))
    assert payload["stdout"] == "total=30"
    assert payload["output_files"][0]["filename"] == "chart.png"
