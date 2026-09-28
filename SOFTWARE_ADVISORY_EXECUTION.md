# Software Design & Code Advisory — Verified Artifact Execution

## Implemented flow

```text
Clarification → Design → Coding → Dependency Assumptions
→ Edge Cases → Testing → Code Review → Documentation
→ Evaluation → Report
```

## Generated source artifacts

Coding returns complete files rather than descriptions. Every path is normalized as a safe relative path. Python files must pass `ast.parse()`; every other file receives truncation and delimiter validation before it can ship. An incomplete or unparseable Coding response is regenerated up to three times and fails the stage if still invalid.

Accepted files are persisted in `generated_file_artifacts` with task ID, run ID, path, content, SHA-256 hash, language, generation attempt, parse status, execution status, and test evidence. Authenticated endpoints list and download files:

- `GET /api/tasks/{task_id}/artifacts`
- `GET /api/tasks/{task_id}/artifacts/{artifact_id}/download`

## Stage 1 test execution

For Python output, Testing generates complete pytest files. OrchestAI writes source and test files to a per-run temporary directory and runs each test file with:

- No shell invocation
- A minimal environment with credentials removed
- Python-level socket/network blocking
- Static rejection of direct subprocess, shell, destructive cleanup, or unmocked HTTP/AWS tests
- Configurable timeout per test file (`SOFTWARE_TEST_FILE_TIMEOUT_SECONDS`, default 120)
- Configurable total suite limit (`SOFTWARE_TEST_SUITE_TIMEOUT_SECONDS`, default 600)
- JUnit evidence parsing for each test case
- Captured, bounded stdout and stderr excerpts
- A persisted `test_execution` agent-step run plus `test_suite_started`, per-file `test_file_finished`, and `test_suite_finished` SSE events

Before subprocess launch, tests are refused when they contain credential-shaped values, real endpoints without an explicit live-service skip, direct shell/subprocess calls, or unmocked HTTP/AWS clients. Refused suites remain **PROPOSED** in the report with the reason `not executed: unsafe test content`; they are never silently skipped.

Tests that need a live service must call `pytest.skip("requires live service")`. Stage 1 reports non-Python suites as PROPOSED until a safe language-specific runner is available.

This subprocess runner reduces accidental access but is not an operating-system security boundary. It is suitable for the controlled Stage 1 prototype; hostile-code execution still requires a stronger sandbox in a later stage.

## Repair budget

When an executed suite fails, Coding receives the complete failure evidence plus every actionable merged finding still marked `still_open`. A repair round can therefore correct test failures and cross-file/dependency inconsistencies together. OrchestAI syntax-validates every regenerated file and reruns the complete test suite after each accepted code change. The entire task has one shared maximum of two repair rounds.

The final state is one of:

- **EXECUTED** — tests ran with no failures or errors.
- **FAILED** — tests ran and still failed after the available repair budget.
- **PROPOSED** — tests were generated but could not safely run in the Stage 1 runner.
- **INCOMPLETE** — generation failed syntax/truncation validation; incomplete files are not shipped as complete implementations.

The report assembler enforces this vocabulary for every shipped file. FAILED always includes the real failing/error count and test names; it is never rewritten as PROPOSED after the two-round budget is exhausted. The Limitations section is generated directly from these file statuses and their persisted test evidence.

## Implementation compliance gate

Immediately after Coding, a required quality gate compares the original request and Design output with the persisted generated files. It produces a requirement-by-requirement matrix with `implemented`, `missing`, or `placeholder` status and requires concrete file evidence for every implemented capability.

The gate combines a semantic model review with deterministic source checks. It rejects dummy/fake/placeholder classes, identity-return stubs, empty functions, TODO or NotImplemented behavior, and infrastructure clients or model loading performed as unsafe module-import side effects. Syntax validity or passing shallow tests is not sufficient evidence that the requested implementation exists.

Additional deterministic protections cover four evasions observed in generated anomaly-detection projects:

- `silent_model_fallback` flags a broad `Exception`/`BaseException` handler in a model loading, prediction, scoring, or inference path when it replaces failure with a constant/default result.
- `unused_test_stub` compares module-level AWS clients used by source code with instances wrapped by `botocore.stub.Stubber`; a detached fixture that is neither injected into the SUT nor patched over its real client is rejected.
- Every requirement row contains a Verification value: `executed`, `skipped-only`, or `none`. Lexically matched proposed and executed test evidence is evaluated deterministically. Skipped-only or absent coverage downgrades the row to `MISSING — verification`.
- `environment_tampering` rejects generated deliverable code that mutates `os.environ`, calls environment mutators, or branches on known sandbox/workspace markers.

Compliance findings retain a machine-readable code, severity, file, and line number. The report groups them by finding code so a deterministic failure is distinguishable from the semantic implementation review.

Failed compliance is sent back to Coding for regeneration within the same two-round task-wide repair budget used by test failures. Every accepted repair is syntax-validated, rechecked for cross-file consistency, persisted as a new artifact attempt, and audited again. Testing also re-runs compliance after any test-driven code repair.

If the budget is exhausted, the workflow may still produce an advisory deliverable, but its files are labelled **FAILED** with the unresolved compliance reason. A passing test count can never override a failed implementation-compliance result.

## Consistency quality gate

Generated files are re-analyzed after Coding and after every repair. Cross-file consistency and Dependency Assumptions both write to the persisted `software_findings` registry for the task run. Each record contains an ID, kind, severity, involved files, description, and lifecycle status.

Every finding starts as `detected`. Before Evaluation and Report, OrchestAI checks the final generated artifacts and transitions it to `fixed_by_regeneration` or `still_open`. A cross-file finding becomes fixed only when the final deterministic analysis no longer exhibits it. Dependency findings remain conservatively open unless a deterministic later pass proves their removal.

Semantic deduplication is independent of the detecting agent. If both analyzers identify the same `scaler.mean_` mismatch, one record is retained rather than separate Cross-file and Dependency copies.

The two report sections are filtered projections of this registry. The assembler confirms that every ID appears once, under the correct kind, and with the same final status. On a projection mismatch it performs exactly one deterministic automatic revision by rebuilding both views from the registry; a second mismatch fails the quality gate.

Evaluation checks the merged list and the report assembler rejects contradictory or duplicate consistency statements. This catches naming mismatches such as `scaler.mean_` versus `scaler_mean`, or inconsistent `pca_components`/`pca_explained` interfaces.

## Report contract

The report contains:

- One status per generated file
- Artifact path and SHA-256 hash
- Parse result
- Passed, failed, error, and skipped test counts
- Per-test status and one-line output evidence under **Test results**
- Merged consistency findings
- Dependency assumptions without duplicating inconsistencies
- Code-review checklist
- Documentation references associated with artifact paths
- Reality-based limitations describing what ran, failed, or remained proposed

Documentation Generator output no longer repeats full source files. Generated source is shown once in the implementation section and retained as a downloadable task artifact.
