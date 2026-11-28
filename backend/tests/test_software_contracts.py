from app.services.software_contracts import (
    SCHEMA_CONTROLLER_RULES, TEST_CONTRACT_RULES, INTEGRATION_CRITIC_RULES,
    merge_integration_audit,
)


def test_contracts_preserve_partial_update_and_state_semantics():
    assert "PUT is not automatically partial" in SCHEMA_CONTROLLER_RULES
    assert "effective merged resource state" in SCHEMA_CONTROLLER_RULES
    assert "declared dependency versions" in SCHEMA_CONTROLLER_RULES
    assert "Different initial state" in TEST_CONTRACT_RULES
    assert "partial=True/patch" in INTEGRATION_CRITIC_RULES


def test_integration_defect_blocks_green_tests_and_keeps_matrix():
    row = {"requirement": "Partial update", "status": "missing",
           "files": ["routes.py", "schemas.py"], "evidence": "load(partial=True) calls unconditional required-field validator"}
    result = merge_integration_audit({"passed": True, "issues": []}, {"requirements": [row], "issues": []})
    assert not result["passed"]
    assert result["integration_matrix"] == [row]
    assert result["findings"][0]["code"] == "integration_contract"


def test_recheck_replaces_stale_matrix_without_erasing_other_errors():
    previous = {"passed": False, "issues": ["old defect", "syntax error"], "integration_issues": ["old defect"]}
    result = merge_integration_audit(previous, {"requirements": [{"requirement": "partial", "status": "implemented"}], "issues": []})
    assert result["issues"] == ["syntax error"]
    assert not result["passed"]


def test_empty_audit_does_not_pass():
    assert not merge_integration_audit({"passed": True}, {})["passed"]
