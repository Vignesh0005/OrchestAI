from app.services.execution import _file_statuses, _normalise_implementation_compliance
from app.services.implementation_compliance import apply_verification_coverage, inspect_implementation, inspect_test_integrity


def test_detects_dummy_identity_implementation_and_import_side_effect() -> None:
    files = [{
        "filename": "model.py",
        "language": "python",
        "code": """import boto3

s3 = boto3.client('s3')

class DummyAutoencoder:
    def predict(self, values):
        return values
""",
    }]
    issue_codes = {item["code"] for item in inspect_implementation(files)}
    assert {"placeholder-name", "identity-placeholder", "import-side-effect"} <= issue_codes


def test_accepts_concrete_dependency_injected_implementation() -> None:
    files = [{
        "filename": "service.py",
        "language": "python",
        "code": """def make_s3_client(factory):
    return factory('s3')

def normalize(values, mean):
    return [(value - mean) for value in values]
""",
    }]
    assert inspect_implementation(files) == []


def test_compliance_failure_overrides_passing_test_status() -> None:
    compliance = _normalise_implementation_compliance({
        "summary": "A requested model is absent.",
        "requirements": [{
            "requirement": "Train a real autoencoder",
            "status": "placeholder",
            "evidence": "Only an identity return exists.",
            "files": ["model.py"],
        }],
        "issues": ["Autoencoder behavior is a placeholder."],
    }, [])
    statuses = _file_statuses(
        [{"filename": "model.py"}],
        {"status": "executed", "counts": {"passed": 4, "failed": 0, "error": 0, "skipped": 0}},
        compliance,
    )
    assert statuses[0]["status"] == "FAILED"
    assert "implementation compliance failed" in statuses[0]["failure_summary"]


def test_flags_broad_model_exception_with_constant_fallback() -> None:
    issues = inspect_implementation([{"filename": "model.py", "language": "python", "code": """def score(model, values):
    try:
        return model.decision_function(values)
    except Exception:
        return 0.0
"""}])
    assert "silent_model_fallback" in {item["code"] for item in issues}


def test_allows_narrow_model_exception_handling() -> None:
    issues = inspect_implementation([{"filename": "model.py", "language": "python", "code": """def score(model, values):
    try:
        return model.decision_function(values)
    except ValueError as error:
        raise RuntimeError('invalid model input') from error
"""}])
    assert "silent_model_fallback" not in {item["code"] for item in issues}


def test_flags_unused_stubber_instance() -> None:
    source = [{"filename": "ingest.py", "language": "python", "code": "import boto3\ns3 = boto3.client('s3')\ndef fetch():\n    return s3.list_buckets()\n"}]
    tests = [{"filename": "test_ingest.py", "language": "python", "code": "from botocore.stub import Stubber\nimport boto3\nfrom ingest import fetch\ndef test_fetch():\n    client = boto3.client('s3')\n    stub = Stubber(client)\n    fetch()\n"}]
    assert "unused_test_stub" in {item["code"] for item in inspect_test_integrity(source, tests)}


def test_allows_injected_stubber_instance() -> None:
    source = [{"filename": "ingest.py", "language": "python", "code": "import boto3\ns3 = boto3.client('s3')\ndef fetch(client):\n    return client.list_buckets()\n"}]
    tests = [{"filename": "test_ingest.py", "language": "python", "code": "from botocore.stub import Stubber\nimport boto3\nfrom ingest import fetch\ndef test_fetch():\n    client = boto3.client('s3')\n    stub = Stubber(client)\n    fetch(client)\n"}]
    assert inspect_test_integrity(source, tests) == []


def test_requirement_without_executed_coverage_is_missing() -> None:
    rows = apply_verification_coverage(
        [{"requirement": "Train anomaly model", "status": "implemented", "evidence": "train.py", "files": ["train.py"]}],
        [{"name": "test_train_anomaly_model", "scenario": "train model", "expected_result": "model fitted"}],
        {"tests": [{"name": "tests/test_train.py::test_train_anomaly_model", "status": "skipped"}]},
    )
    assert rows[0]["status"] == "missing"
    assert rows[0]["verification"] == "skipped-only"


def test_requirement_with_executed_coverage_stays_implemented() -> None:
    rows = apply_verification_coverage(
        [{"requirement": "Train anomaly model", "status": "implemented", "evidence": "train.py", "files": ["train.py"]}],
        [{"name": "test_train_anomaly_model", "scenario": "train model", "expected_result": "model fitted"}],
        {"tests": [{"name": "tests/test_train.py::test_train_anomaly_model", "status": "passed"}]},
    )
    assert rows[0]["status"] == "implemented"
    assert rows[0]["verification"] == "executed"


def test_flags_environment_tampering_but_allows_environment_reads() -> None:
    violation = inspect_implementation([{"filename": "api.py", "language": "python", "code": "import os\nos.environ.setdefault('ANYIO_DISABLE_SOCKETPAIR', '1')\n"}])
    legitimate = inspect_implementation([{"filename": "config.py", "language": "python", "code": "import os\nport = int(os.environ.get('PORT', '8000'))\n"}])
    assert "environment_tampering" in {item["code"] for item in violation}
    assert "environment_tampering" not in {item["code"] for item in legitimate}


def test_anomaly_incident_regression_catches_all_static_evasions() -> None:
    source = [{"filename": "api.py", "language": "python", "code": """import os
os.environ.setdefault('ANYIO_DISABLE_SOCKETPAIR', '1')
class DummyAutoencoder:
    def predict(self, values):
        return values
def anomaly_score(model, values):
    try:
        return model.decision_function(values)
    except Exception:
        return 0.0
"""}]
    codes = {item["code"] for item in inspect_implementation(source)}
    assert {"environment_tampering", "placeholder-name", "identity-placeholder", "silent_model_fallback"} <= codes
