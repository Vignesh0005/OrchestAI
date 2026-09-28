import asyncio
from types import SimpleNamespace

import httpx
from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.models import AgentStepRun, ClarificationQuestion, ExecutionPlan, Task, TaskDocument, TaskResult, TaskRun, User
from app.services import execution
from app.services.software_findings import cross_file_entries, finalize_findings, upsert_findings


def test_connection_failure_identifies_ollama_endpoint() -> None:
    request = httpx.Request("POST", f"{execution.settings.ollama_base_url}/api/generate")
    message = execution._failure_message(httpx.ConnectError("connection refused", request=request))

    assert execution.settings.ollama_base_url in message
    assert "Could not connect to Ollama" in message


def test_regenerated_anomaly_interfaces_mark_original_findings_fixed() -> None:
    initial = {"inconsistencies": [
        {"source_file": "inference.py", "target_file": "model.py", "reference": "scaler.mean_", "message": "scaler.mean_ does not match scaler_mean."},
        {"source_file": "inference.py", "target_file": "model.py", "reference": "pca_components", "message": "pca_components does not match pca_components_."},
    ]}
    with SessionLocal() as db:
        user = User(full_name="Finding Test", email="finding-fix@example.com", password_hash="unused")
        db.add(user); db.flush()
        task = Task(user_id=user.id, title="Anomaly", prompt="Generate anomaly detection code and tests.", activity_id="software-development", priority="medium", status="running")
        db.add(task); db.flush()
        run = TaskRun(task_id=task.id, status="running")
        db.add(run); db.flush()
        stored = upsert_findings(db, task, run, "cross_file", cross_file_entries(initial))
        assert all(item.status == "detected" for item in stored)
        final = finalize_findings(db, run.id, {"inconsistencies": []})
        assert {item.status for item in final} == {"fixed_by_regeneration"}
        db.rollback()


def setup_module() -> None:
    Base.metadata.create_all(bind=engine)


def teardown_module() -> None:
    Base.metadata.drop_all(bind=engine)


def test_prepare_and_execute_persist_the_pipeline(monkeypatch) -> None:
    async def fake_json(prompt, **kwargs):
        if '"questions"' in prompt:
            return {"questions": [], "plan_notes": "Ready"}
        if "activity-specific contract" in prompt:
            return {
                "title": "Verified report",
                "executive_summary": "A concise result.",
                "findings": [],
                "recommendations": ["Proceed carefully."],
                "limitations": ["No external sources supplied."],
                "open_questions": [],
                "sources": ["invented.pdf"],
            }
        return {"summary": "Useful output", "findings": ["One finding"], "assumptions": [], "citations": ["invented.pdf"]}

    monkeypatch.setattr(execution.ollama, "generate_json", fake_json)

    with SessionLocal() as db:
        user = User(full_name="Engine User", email="engine@example.com", password_hash="unused")
        db.add(user)
        db.flush()
        task = Task(
            user_id=user.id,
            title="Test pipeline",
            prompt="Prepare a sufficiently detailed research report for an engine test.",
            activity_id="research-report",
            priority="medium",
            agent_selection="automatic",
            status="planning",
        )
        db.add(task)
        db.commit()
        task_id = task.id

    asyncio.run(execution.prepare_task(task_id))
    with SessionLocal() as db:
        task = db.get(Task, task_id)
        plan = db.scalar(select(ExecutionPlan).where(ExecutionPlan.task_id == task_id))
        assert task.status == "waiting_for_approval"
        assert plan is not None
        assert [step["agent_id"] for step in plan.steps] == list(execution.ACTIVITY_PIPELINES["research-report"])
        plan.status = "approved"
        run = TaskRun(task_id=task_id)
        db.add(run)
        db.commit()
        run_id = run.id

    asyncio.run(execution.execute_task(task_id, run_id))
    with SessionLocal() as db:
        task = db.get(Task, task_id)
        run = db.get(TaskRun, run_id)
        result = db.scalar(select(TaskResult).where(TaskResult.task_id == task_id))
        steps = db.scalars(select(AgentStepRun).where(AgentStepRun.run_id == run_id)).all()
        assert task.status == "completed"
        assert run.status == "completed"
        assert len(steps) == len(execution.ACTIVITY_PIPELINES["research-report"])
        assert result is not None
        assert result.structured_output["model"] == execution.settings.general_model
        assert "No registered source was verified" in result.content
        assert "invented.pdf" not in result.content


def test_failed_step_retry_restores_completed_outputs(monkeypatch) -> None:
    async def fake_json(prompt, **kwargs):
        return {"title": "Resumed report", "executive_summary": "Finished from the failed step.", "findings": [], "datasets": [], "timelines": [], "visual_notes": [], "recommendations": [], "limitations": [], "open_questions": [], "sources": []}

    monkeypatch.setattr(execution.ollama, "generate_json", fake_json)
    with SessionLocal() as db:
        user = User(full_name="Retry User", email="retry-step@example.com", password_hash="unused")
        db.add(user)
        db.flush()
        task = Task(user_id=user.id, title="Retry", prompt="Prepare a sufficiently detailed report for retry testing.", activity_id="research-report", priority="medium", agent_selection="automatic", status="failed")
        db.add(task)
        db.flush()
        db.add(ExecutionPlan(task_id=task.id, steps=[{"agent_id": "analysis", "title": "Analysis", "description": "Analyze"}, {"agent_id": "report", "title": "Report", "description": "Report"}], status="approved"))
        previous = TaskRun(task_id=task.id, status="failed", current_step=2, error="model error")
        db.add(previous)
        db.flush()
        prior_output = {"agent_id": "analysis", "content": "analysis complete", "data": {"summary": "done", "findings": [], "assumptions": [], "citations": []}, "model": "test"}
        db.add(AgentStepRun(run_id=previous.id, agent_id="analysis", position=1, status="completed", output=prior_output, attempt=1))
        db.add(AgentStepRun(run_id=previous.id, agent_id="report", position=2, status="failed", error="model error", attempt=1))
        resumed = TaskRun(task_id=task.id, status="pending", current_step=1)
        db.add(resumed)
        db.commit()
        task_id, previous_id, resumed_id = task.id, previous.id, resumed.id

    asyncio.run(execution.execute_task(task_id, resumed_id, 2, previous_id))
    with SessionLocal() as db:
        steps = list(db.scalars(select(AgentStepRun).where(AgentStepRun.run_id == resumed_id).order_by(AgentStepRun.position)))
        assert [(step.agent_id, step.status, step.attempt) for step in steps] == [("analysis", "completed", 1), ("report", "completed", 2)]
        assert db.get(TaskRun, resumed_id).status == "completed"


def test_custom_workflow_runs_in_order_and_aggregates_without_report(monkeypatch) -> None:
    async def fake_json(prompt, **kwargs):
        return {"summary": "Completed specialist contribution.", "findings": ["A concrete finding."], "assumptions": [], "citations": []}

    monkeypatch.setattr(execution.ollama, "generate_json", fake_json)
    snapshot = {"workflow_id": "pinned", "version": 2, "name": "Three nodes", "compiled_steps": []}
    with SessionLocal() as db:
        user = User(full_name="Custom Runtime", email="custom-runtime@example.com", password_hash="unused")
        db.add(user); db.flush()
        task = Task(user_id=user.id, title="Custom", prompt="Run a complete three specialist custom workflow for this request.", activity_id="custom-workflow", priority="medium", status="running", workflow_version=2, workflow_snapshot=snapshot)
        db.add(task); db.flush()
        steps = [{"agent_id": agent, "title": agent.title(), "description": "Contribute", "node_id": agent, "node_type": "agent", "instructions": f"Constraint for {agent}"} for agent in ("research", "analysis", "synthesis")]
        db.add(ExecutionPlan(task_id=task.id, steps=steps, status="approved"))
        run = TaskRun(task_id=task.id, workflow_snapshot=snapshot)
        db.add(run); db.commit()
        task_id, run_id = task.id, run.id
    asyncio.run(execution.execute_task(task_id, run_id))
    with SessionLocal() as db:
        completed = list(db.scalars(select(AgentStepRun).where(AgentStepRun.run_id == run_id).order_by(AgentStepRun.position)))
        result = db.scalar(select(TaskResult).where(TaskResult.task_id == task_id))
        assert [step.agent_id for step in completed] == ["research", "analysis", "synthesis"]
        assert all(step.status == "completed" for step in completed)
        assert result.structured_output["result_kind"] == "ordered_aggregation"
        assert result.structured_output["workflow_snapshot"]["version"] == 2
        assert "not a unified report" in result.content


def test_custom_workflow_checkpoint_pauses_with_real_step_status(monkeypatch) -> None:
    async def fake_json(prompt, **kwargs):
        return {"summary": "First step finished.", "findings": [], "assumptions": [], "citations": []}

    monkeypatch.setattr(execution.ollama, "generate_json", fake_json)
    with SessionLocal() as db:
        user = User(full_name="Checkpoint Runtime", email="checkpoint-runtime@example.com", password_hash="unused")
        db.add(user); db.flush()
        task = Task(user_id=user.id, title="Checkpoint", prompt="Run a custom workflow that requires a human approval checkpoint.", activity_id="custom-workflow", priority="medium", status="running", workflow_snapshot={"version": 1})
        db.add(task); db.flush()
        db.add(ExecutionPlan(task_id=task.id, status="approved", steps=[
            {"agent_id": "research", "title": "Research", "description": "Research", "node_type": "agent", "node_id": "a", "instructions": ""},
            {"agent_id": "user-approval", "title": "Review", "description": "Review partial work", "node_type": "approval", "node_id": "gate", "instructions": ""},
            {"agent_id": "report", "title": "Report", "description": "Finish", "node_type": "agent", "node_id": "b", "instructions": ""},
        ]))
        run = TaskRun(task_id=task.id, workflow_snapshot=task.workflow_snapshot)
        db.add(run); db.commit(); task_id, run_id = task.id, run.id
    asyncio.run(execution.execute_task(task_id, run_id))
    with SessionLocal() as db:
        task, run = db.get(Task, task_id), db.get(TaskRun, run_id)
        steps = list(db.scalars(select(AgentStepRun).where(AgentStepRun.run_id == run_id).order_by(AgentStepRun.position)))
        checkpoint = db.scalar(select(ClarificationQuestion).where(ClarificationQuestion.run_id == run_id))
        assert task.status == run.status == "waiting_for_input"
        assert [(step.agent_id, step.status) for step in steps] == [("research", "completed"), ("user-approval", "waiting_for_input")]
        assert checkpoint.kind == "user_approval" and checkpoint.node_id == "gate"
        assert checkpoint.question == "Review: Review the Research output shown below and decide whether the remaining workflow should continue."


def test_prepare_falls_back_to_manual_plan_when_clarification_fails(monkeypatch) -> None:
    async def broken_json(prompt, **kwargs):
        raise ValueError("invalid model JSON")

    monkeypatch.setattr(execution.ollama, "generate_json", broken_json)

    with SessionLocal() as db:
        user = User(full_name="Fallback User", email="fallback@example.com", password_hash="unused")
        db.add(user)
        db.flush()
        task = Task(
            user_id=user.id,
            title="Manual plan fallback",
            prompt="Create a strategy from the supplied requirements.",
            activity_id="planning-strategy",
            priority="medium",
            agent_selection="manual",
            selected_agents=["clarification", "research", "option-generation"],
            status="planning",
        )
        db.add(task)
        db.commit()
        task_id = task.id

    asyncio.run(execution.prepare_task(task_id))

    with SessionLocal() as db:
        task = db.get(Task, task_id)
        plan = db.scalar(select(ExecutionPlan).where(ExecutionPlan.task_id == task_id))
        assert task.status == "waiting_for_approval"
        assert plan is not None
        assert [step["agent_id"] for step in plan.steps] == ["clarification", "research", "option-generation"]


def test_migration_prepare_surfaces_local_import_notice(monkeypatch) -> None:
    async def fake_json(prompt, **kwargs):
        return {"questions": [], "plan_notes": "Ready"}

    monkeypatch.setattr(execution.ollama, "generate_json", fake_json)
    with SessionLocal() as db:
        user = User(full_name="Migration User", email="migration@example.com", password_hash="unused")
        db.add(user)
        db.flush()
        task = Task(user_id=user.id, title="Migrate one file", prompt="Migrate this Python 2.7 file to Python 3.11 while preserving behavior.", activity_id="code-migration", priority="medium", agent_selection="automatic", status="planning")
        db.add(task)
        db.flush()
        db.add(TaskDocument(
            task_id=task.id, filename="example.py", content_type="text/x-python", size_bytes=31,
            sha256="a" * 64, extracted_text="from utils import helper\nprint 1", raw_content=b"from utils import helper\nprint 1",
            structured_metadata={"kind": "source_code", "local_imports": ["utils"], "cross_file_notice": "This file imports other local project files (utils)."},
        ))
        db.commit()
        task_id = task.id

    asyncio.run(execution.prepare_task(task_id))
    with SessionLocal() as db:
        task = db.get(Task, task_id)
        questions = list(db.scalars(select(ClarificationQuestion).where(ClarificationQuestion.task_id == task_id)))
        assert task.status == "waiting_for_input"
        assert questions and "local project files" in questions[0].question


def test_planning_formatter_keeps_unknowns_explicit_and_filters_sources() -> None:
    content = execution._final_markdown(
        "planning-strategy",
        {
            "title": "Launch plan",
            "objective": "Create a responsible roadmap.",
            "known_constraints": ["Three months"],
            "assumptions": ["Budget has not been supplied."],
            "recommended_approach": "Validate before scaling.",
            "options": [{"name": "Pilot", "benefit": "Fast feedback", "tradeoff": "Limited reach"}],
            "risks": [{"risk": "Unknown budget", "mitigation": "Confirm before committing spend"}],
            "roadmap": [{"phase": "Discovery", "actions": ["Interview users"], "owner": "TBD", "success_metric": "TBD"}],
            "open_questions": ["What budget is available?"],
            "sources": ["brief.txt", "fabricated.example"],
        },
        {"brief.txt": {"title": "brief.txt", "url": None, "provider": "upload"}},
    )
    assert "Budget has not been supplied" in content
    assert "What budget is available?" in content
    assert "`brief.txt`" in content
    assert "fabricated.example" not in content


def test_agent_markdown_resolves_internal_source_ids_to_links() -> None:
    content = execution._agent_markdown(
        "research",
        {"summary": "Grounded.", "findings": [], "assumptions": [], "citations": ["source-uuid"]},
        {"source-uuid": {"title": "Evidence page", "url": "https://example.com/evidence", "provider": "exa"}},
    )
    assert "[Evidence page](https://example.com/evidence)" in content
    assert "source-uuid" not in content


def test_research_final_report_hides_internal_evidence_metadata() -> None:
    content = execution._final_markdown(
        "research-report",
        {
            "title": "Grounded report",
            "executive_summary": "A concise result.",
            "findings": [{"finding": "The supported finding", "evidence": "Verified claim 1", "confidence": "high"}],
            "recommendations": [],
            "limitations": [],
            "open_questions": [],
            "sources": [],
        },
        {},
    )
    assert "The supported finding" in content
    assert "Evidence:" not in content
    assert "Confidence:" not in content


def test_dataset_normalisation_rejects_unregistered_sources() -> None:
    datasets = execution._normalise_datasets(
        [{
            "title": "Price history", "chart_type": "line", "x_label": "Year", "y_label": "Price", "unit": "USD",
            "series": [{"name": "DDR4", "points": [
                {"label": "2024", "value": 10, "source_id": "verified-source"},
                {"label": "2025", "value": 12, "source_id": "verified-source"},
                {"label": "2026", "value": 99, "source_id": "invented-source"},
            ]}],
        }],
        {"verified-source"},
    )
    assert len(datasets) == 1
    assert [point["label"] for point in datasets[0]["series"][0]["points"]] == ["2024", "2025"]


def test_visual_requirement_detection_and_visible_planning_fallback() -> None:
    requirement = execution.detect_visual_requirement("Include a comparison chart of competitor pricing")
    assert requirement["visual_requested"] is True
    assert requirement["visual_type"] == "comparison_chart"
    assert requirement["visual_requests"][0]["request_id"] == "pricing-comparison"
    content = execution._final_markdown(
        "planning-strategy",
        {
            "title": "Meal-kit entry", "objective": "Evaluate entry.", "known_constraints": [],
            "assumptions": [], "recommended_approach": "Pilot.", "options": [], "risks": [],
            "roadmap": [], "datasets": [],
                "visual_notes": [{"request_id": "pricing-comparison", "title": "Pricing comparison chart", "status": "omitted", "reason": "Insufficient verified data."}],
            "open_questions": [], "sources": [],
        },
        {},
    )
    assert "## Requested visualizations" in content
    assert "Insufficient verified data" in content


def test_aggregator_only_evidence_caps_claim_confidence() -> None:
    assert execution._authority_confidence_cap(["a"], {"a": {"authority": "aggregator"}}) == 0.45
    assert execution._authority_confidence_cap(["a"], {"a": {"authority": "primary"}}) == 1.0


def test_multiple_visual_requests_are_tracked_independently() -> None:
    requirement = execution.detect_visual_requirement(
        "Include a pricing comparison chart, funding/valuation comparison graph, and model release timeline."
    )
    assert {item["request_id"] for item in requirement["visual_requests"]} == {
        "pricing-comparison", "funding-valuation", "release-timeline",
    }
    notes = execution._resolve_visual_outputs(requirement, {
        "datasets": [{"request_id": "pricing-comparison"}], "timelines": [],
    })
    assert [note["status"] for note in notes] == ["rendered", "omitted", "omitted"]


def test_placeholder_dataset_is_rejected() -> None:
    datasets = execution._normalise_datasets([{
        "request_id": "release-timeline", "title": "Broken timeline", "chart_type": "line",
        "x_label": "Date", "y_label": "Model", "unit": "",
        "series": [{"name": "Releases", "points": [
            {"label": "GPT-X", "value": 1, "source_id": "s"},
            {"label": "Claude Y", "value": 1, "source_id": "s"},
        ]}],
    }], {"s"})
    assert datasets == []


def test_named_product_guard_and_official_price_verification() -> None:
    unsupported = execution._deterministic_claim_review(
        SimpleNamespace(id="c1", text="GPT-5.6-Sol costs $4 input and $20 output", source_refs=["official"]),
        {"official": {"authority": "primary", "url": "https://openai.com/pricing", "excerpt": "GPT-5.6 pricing is different."}},
    )
    assert unsupported["status"] == "unsupported"
    assert "Product name not found" in unsupported["reason"]
    verified = execution._deterministic_claim_review(
        SimpleNamespace(id="c2", text="GPT-5.6-Sol costs $4 input and $20 output", source_refs=["official"]),
        {"official": {"authority": "primary", "url": "https://openai.com/pricing", "excerpt": "GPT-5.6-Sol costs $4 input and $20 output per million tokens."}},
    )
    assert verified["status"] == "verified"
    assert verified["confidence"] == 0.95
    review_site = execution._deterministic_claim_review(
        SimpleNamespace(id="c3", text="Cody Enterprise costs $49", source_refs=["review"]),
        {"review": {"authority": "primary", "url": "https://reviews.example/pricing/cody", "excerpt": "Cody Enterprise costs $49."}},
    )
    assert review_site is not None
    assert review_site["status"] != "verified"


def test_verified_timeline_requires_real_labels_and_dates_in_sources() -> None:
    timelines = execution._normalise_timelines([{
        "request_id": "release-timeline", "title": "Releases", "events": [
            {"date": "2026-02-01", "label": "Claude Opus 5", "source_id": "a"},
            {"date": "2026-04-15", "label": "Grok 4.6", "source_id": "b"},
        ],
    }], {"a", "b"}, {
        "a": {"excerpt": "Claude Opus 5 launched on 2026-02-01."},
        "b": {"excerpt": "Grok 4.6 launched on 2026-04-15."},
    })
    assert [event["label"] for event in timelines[0]["events"]] == ["Claude Opus 5", "Grok 4.6"]


def test_software_report_preserves_code_tests_and_review_findings() -> None:
    prior = [
        {"agent_id": "design", "data": {"summary": "Use a library-backed parser.", "findings": ["Define a custom exception."]}},
        {"agent_id": "cross-file-consistency", "data": {"files": ["phone_normalizer.py"], "internal_dependencies": [], "external_dependencies": [], "inconsistencies": []}},
        {"agent_id": "coding", "data": {"summary": "Implemented.", "files": [{"filename": "phone_normalizer.py", "language": "python", "dependencies": ["phonenumbers"], "code": "def normalize(value):\n    return value"}], "findings": []}},
        {"agent_id": "dependency-assumptions", "data": {"summary": "Dependency inspected.", "dependencies": [{"name": "phonenumbers library", "assumed_behavior": "parse() raises NumberParseException for invalid input", "verification_status": "not verified by execution"}]}},
        {"agent_id": "edge-case-enumeration", "data": {"summary": "Cases inspected.", "edge_cases": [
            {"description": "empty string input", "why_it_matters": "Parsing can fail unclearly.", "inspection_status": "appears handled"},
            {"description": "international number with extension", "why_it_matters": "Extension handling may change output.", "inspection_status": "unclear from inspection"},
            {"description": "ambiguous number without region", "why_it_matters": "The inferred country may be wrong.", "inspection_status": "appears unhandled"},
        ]}},
        {"agent_id": "testing", "data": {"summary": "Coverage proposed.", "executed": False, "test_cases": [{"name": "empty input", "scenario": "empty string input", "expected_result": "clear error"}, {"name": "extension", "scenario": "international number with extension", "expected_result": "normalized number"}]}},
        {"agent_id": "code-review", "data": {"summary": "Review complete.", "findings": [{"specific_issue": title, "why_it_matters": f"Risk from {title}.", "manual_verification_or_fix": f"Fix {title}."} for title in ["unvalidated region code", "extension-stripping", "weak blank-input messaging", "missing international-prefix tests", "missing leading-zero tests"]]}},
        {"agent_id": "documentation-generator", "data": {"summary": "Documented proposed behavior.", "module_summary": "Phone normalization module.", "files": [{"filename": "phone_normalizer.py", "language": "python", "doc_block": "\"\"\"Normalize a phone number.\"\"\"", "usage_example": "normalize('+1 202 555 0100')"}]}},
    ]
    data = execution._software_report_data(SimpleNamespace(title="Phone normalization"), prior, [{
        "id": "dependency-1", "kind": "dependency", "severity": "info", "files": [],
        "description": "phonenumbers library: parse() raises NumberParseException for invalid input",
        "status": "still_open",
    }])
    content = execution._software_report_markdown(data)
    assert "```python" in content
    assert "def normalize(value):" in content
    assert "phonenumbers library" in content
    assert "not verified by execution" in content
    assert "ambiguous number without region" in content
    assert "Edge-case coverage gaps" in content
    assert content.count("Manually verify or fix:") == 5
    assert "Proposed test cases — not executed" in content
    assert "Code review checklist — inspection only" in content
    assert "Documentation Generator" in content
    assert "Generated documentation metadata is associated with the persisted artifact" in content
    assert "Normalize a phone number" not in content


def test_placeholder_zero_pricing_chart_is_rejected() -> None:
    datasets = execution._normalise_datasets([{
        "request_id": "pricing-comparison", "title": "Pricing comparison chart", "chart_type": "bar",
        "x_label": "Product", "y_label": "Pricing Model", "unit": "USD",
        "series": [{"name": "Copilot", "points": [
            {"label": "Subscription", "value": 0, "source_id": "s"},
            {"label": "Usage-based", "value": 0, "source_id": "s"},
        ]}],
    }], {"s"})
    assert datasets == []


def test_coding_output_requires_actual_code() -> None:
    try:
        execution._normalise_coding_data({"filename": "example.py", "code": ""})
    except ValueError as error:
        assert "required complete code" in str(error)
    else:
        raise AssertionError("Missing code must fail the Coding stage.")
