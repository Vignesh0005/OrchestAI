"""Shared generation and integration-review constraints for software artifacts."""

SCHEMA_CONTROLLER_RULES = """
MULTI-STAGE REQUEST VALIDATION AND API CONTRACT
Define creation versus modification semantics explicitly from the approved requirements.
PUT is not automatically partial; preserve replacement semantics where required. For PATCH
or explicitly partial PUT, inspect the partial/patch flag in schema-wide validators.
Skip presence checks for untouched fields, but validate supplied values and cross-field
invariants against the effective merged resource state. Never disable authentication,
authorization, uniqueness, or required business invariants to make partial updates pass.
For empty updates use the approved no-op/rejection contract consistently; if unspecified,
state the decision instead of inventing incompatible behaviors.
Use the actual APIs of the declared dependency versions (Pydantic, Marshmallow, Zod,
SQLAlchemy, etc.). Prefer supported explicit statement execution, not legacy query APIs.
Do not silently upgrade a pinned stack or claim that an unverified version is latest.
Separate serialization, validation, transport responses, and business logic. Plain
Marshmallow schemas use dump() with the framework response serializer, not jsonify().
Catch specific validation exceptions, not Exception/BaseException around data loading.
Unexpected programming errors must remain actionable without exposing secrets to clients.
Centralize infrastructure initialization in factories/startup; inject configuration before
database initialization. No table creation in route handlers or import-time clients.
"""

TEST_CONTRACT_RULES = """
TEST CAUSALITY AND LOGICAL CONSISTENCY
Before emitting tests, compare cases for the same route/method and payload AND initial
state, credentials, and configuration. Identical contexts cannot expect conflicting outcomes.
Different initial state may legitimately yield different outcomes; document it explicitly.
Test creation and partial/replacement updates against the approved contract. Do not require
omitted creation-only fields on a supported partial update. Cover supplied invalid values,
cross-field invariants, and the single chosen empty-update behavior.
Use setup/teardown fixtures, isolated temporary storage and transaction cleanup. Configure
the application before creating its database/session. No per-assertion storage reconfiguration.
Never weaken assertions, delete valid tests, or change business semantics just to pass.
"""

INTEGRATION_CRITIC_RULES = """
SYSTEM INTEGRATION CRITIC
Audit the final source and test files together, not summaries. Trace partial=True/patch
calls from controllers into schema-wide validators: creation-only presence checks must
respect partial state. Check effective-state invariants are still enforced.
Compare test assertions for identical route, method, payload and initial state, and compare
their expected behavior with the approved contract. Do not call distinct fixtures or states
contradictory. Check centralized startup versus route-time and redundant storage initialization.
Check library APIs against declared versions, not assumed latest versions.
Return issues only with concrete file/function evidence, observed conflicting behavior,
and a suggested correction. This is static/model-assisted review, not proof of execution.
Use the requirements matrix: requirement, status (implemented/missing/placeholder), files,
evidence. In issues list every integration defect individually; use missing for a broken
integration contract. Do not repair by weakening valid tests or skipping validation wholesale.
"""


def merge_integration_audit(compliance: dict, audit: dict) -> dict:
    """Replace previous audit evidence on recheck; preserve other gate failures."""
    previous = set(compliance.get("integration_issues", []))
    current = [str(x) for x in audit.get("issues", []) if str(x).strip()]
    if not audit.get("requirements"):
        current.append("Integration audit returned no contract checks; integration remains unverified.")
    for row in audit.get("requirements", []):
        if row.get("status") != "implemented":
            current.append(f"{row.get('requirement', 'Integration')}: {row.get('evidence', 'Unresolved integration defect')}")
    current = list(dict.fromkeys(current))
    issues = [x for x in compliance.get("issues", []) if x not in previous]
    result = {**compliance, "issues": list(dict.fromkeys([*issues, *current])),
              "integration_issues": current, "integration_matrix": audit.get("requirements", [])}
    result["findings"] = [x for x in compliance.get("findings", []) if x.get("code") != "integration_contract"] + [
        {"code": "integration_contract", "file": "project", "line": 0,
         "description": issue, "severity": "high"} for issue in current
    ]
    result["passed"] = bool(compliance.get("passed")) and not current
    return result
