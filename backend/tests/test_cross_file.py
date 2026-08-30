from app.services.cross_file import analyze_source_unit


def test_three_valid_python_files_resolve_internal_symbols() -> None:
    result = analyze_source_unit([
        {"filename": "models.py", "code": "class User:\n    pass\n"},
        {"filename": "service.py", "code": "from models import User\n\ndef create():\n    return User()\n"},
        {"filename": "main.py", "code": "from service import create\n\nprint(create())\n"},
    ])
    assert result["inconsistencies"] == []
    assert len(result["internal_dependencies"]) == 2


def test_missing_imported_symbol_is_reported() -> None:
    result = analyze_source_unit([
        {"filename": "helper.py", "code": "def present():\n    return True\n"},
        {"filename": "main.py", "code": "from helper import missing\n"},
    ])
    assert result["inconsistencies"][0]["reference"] == "missing"


def test_internal_and_external_dependencies_are_distinguished() -> None:
    result = analyze_source_unit([
        {"filename": "helper.py", "code": "def normalize():\n    return None\n"},
        {"filename": "main.py", "code": "from helper import normalize\nimport phonenumbers\n"},
    ])
    assert any(item["target_file"] == "helper.py" for item in result["internal_dependencies"])
    assert any(item["dependency"] == "phonenumbers" for item in result["external_dependencies"])
