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


def test_typescript_default_named_and_index_exports_are_checked() -> None:
    result = analyze_source_unit([
        {"filename": "src/models/index.ts", "code": "export default class User {}\nexport const role = 'admin'\n"},
        {"filename": "src/main.ts", "code": "import User, { role, missing } from './models'\nnew User()\n"},
    ])
    assert any(item["target_file"] == "src/models/index.ts" for item in result["internal_dependencies"])
    assert [item["reference"] for item in result["inconsistencies"]] == ["missing"]


def test_go_same_package_reference_and_package_mismatch_are_detected() -> None:
    result = analyze_source_unit([
        {"filename": "helper.go", "code": "package app\nfunc Normalize() string { return \"ok\" }\n"},
        {"filename": "main.go", "code": "package app\nfunc main() { Normalize() }\n"},
    ])
    assert any(item["references"] == ["Normalize"] for item in result["internal_dependencies"])
    mismatch = analyze_source_unit([
        {"filename": "a.go", "code": "package one\n"},
        {"filename": "b.go", "code": "package two\n"},
    ])
    assert any("different packages" in item["message"] for item in mismatch["inconsistencies"])


def test_additional_languages_resolve_uploaded_types_and_modules() -> None:
    fixtures = [
        ([{"filename": "User.java", "code": "package app; public class User {}"}, {"filename": "Main.java", "code": "package app; import app.User; class Main { User user; }"}], "User.java"),
        ([{"filename": "User.cs", "code": "namespace App; public class User {}"}, {"filename": "Main.cs", "code": "using App; class Main { User user; }"}], "User.cs"),
        ([{"filename": "models.rs", "code": "pub struct User {}"}, {"filename": "main.rs", "code": "mod models; use crate::models::User;"}], "models.rs"),
        ([{"filename": "user.php", "code": "<?php namespace App; class User {}"}, {"filename": "main.php", "code": "<?php use App\\User; $u = new User();"}], "user.php"),
        ([{"filename": "user.rb", "code": "class User\nend\n"}, {"filename": "main.rb", "code": "require_relative 'user'\nUser.new\n"}], "user.rb"),
        ([{"filename": "User.kt", "code": "package app\nclass User"}, {"filename": "Main.kt", "code": "package app\nimport app.User\nval user = User()"}], "User.kt"),
        ([{"filename": "User.swift", "code": "struct User {}"}, {"filename": "Main.swift", "code": "let user = User()"}], "User.swift"),
    ]
    for files, target in fixtures:
        result = analyze_source_unit(files)
        assert any(item["target_file"] == target for item in result["internal_dependencies"]), (target, result)
