from __future__ import annotations

import asyncio
import base64
from datetime import datetime, timezone
from difflib import SequenceMatcher
import json
import logging
import re
from uuid import UUID, uuid4
from urllib.parse import urlparse

import httpx
from sqlalchemy import delete, select

from app.config import settings
from app.database import SessionLocal
from app.models import (
    AgentStepRun,
    Claim,
    ClarificationQuestion,
    ExecutionEvent,
    ExecutionPlan,
    Task,
    TaskDocument,
    TaskResult,
    TaskRun,
    TaskSource,
)
from app.services.ollama import OllamaService
from app.services.pipeline import ACTIVITY_PIPELINES, AGENTS
from app.services.sandbox import SandboxResult, run_sandboxed
from app.services.migration import cross_file_notice, merge_local_dependencies
from app.services.cross_file import analyze_source_unit
from app.services.compiler_validation import validate_source_unit
from app.services.retrieval import (
    RetrievalService,
    build_claim_search_queries,
    build_planning_search_queries,
    build_search_queries,
    filter_relevant_sources,
    has_usable_numeric_evidence,
    needs_numeric_evidence,
    rank_sources,
    select_claim_sources,
    source_authority,
)


ollama = OllamaService(settings)
retrieval = RetrievalService(settings)
logger = logging.getLogger(__name__)


def _failure_message(error: Exception) -> str:
    if isinstance(error, httpx.TimeoutException):
        return "The model or external service timed out. Retry this failed step when the service is responsive."
    if isinstance(error, httpx.ConnectError):
        return (
            f"Could not connect to Ollama at {settings.ollama_base_url}. "
            "Start Ollama (or correct OLLAMA_BASE_URL), confirm the model is available, then retry this failed step."
        )
    if isinstance(error, httpx.HTTPStatusError):
        status = error.response.status_code
        if status in {401, 403}:
            return "A configured external service rejected its credentials. Check the Ollama Cloud or search API key."
        if status == 429:
            return "The external service rate limit or quota was reached. Wait briefly, then retry this step."
        return f"An external service returned HTTP {status}. Retry the failed step or inspect the backend log."
    if isinstance(error, ValueError):
        return f"The agent returned an invalid structured result: {error}"
    return f"Unexpected workflow error ({type(error).__name__}). Retry the failed step or inspect the backend log."

STRING_ARRAY = {"type": "array", "items": {"type": "string", "maxLength": 600}, "maxItems": 8}
AGENT_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "maxLength": 1200},
        "findings": {"type": "array", "items": {"type": "string", "maxLength": 600}, "maxItems": 5},
        "assumptions": {"type": "array", "items": {"type": "string", "maxLength": 600}, "maxItems": 3},
        "citations": {"type": "array", "items": {"type": "string", "maxLength": 255}, "maxItems": 5},
    },
    "required": ["summary", "findings", "assumptions", "citations"],
}
CLARIFICATION_SCHEMA = {
    "type": "object",
    "properties": {"questions": STRING_ARRAY, "plan_notes": {"type": "string"}},
    "required": ["questions", "plan_notes"],
}
COMPETITOR_SEARCH_SCHEMA = {
    "type": "object",
    "properties": {
        "industry": {"type": "string"},
        "competitors": {"type": "array", "items": {"type": "string"}, "maxItems": 5},
    },
    "required": ["industry", "competitors"],
}
CLAIM_REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "claim_id": {"type": "string"},
        "status": {"type": "string", "enum": ["verified", "contradicted", "unsupported"]},
        "confidence": {"type": "number"},
        "reason": {"type": "string"},
    },
    "required": ["claim_id", "status", "confidence", "reason"],
}
GATE_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "reviews": {"type": "array", "items": CLAIM_REVIEW_SCHEMA},
        "findings": STRING_ARRAY,
        "assumptions": STRING_ARRAY,
        "citations": STRING_ARRAY,
    },
    "required": ["summary", "reviews", "findings", "assumptions", "citations"],
}
CODING_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"}, "filename": {"type": "string"},
        "code": {"type": "string"}, "language": {"type": "string"},
        "dependencies": STRING_ARRAY, "findings": STRING_ARRAY,
    },
    "required": ["summary", "filename", "code", "language", "dependencies", "findings"],
}
MULTI_FILE_CODING_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "files": {"type": "array", "minItems": 1, "maxItems": 3, "items": {"type": "object", "properties": {
            "filename": {"type": "string"}, "code": {"type": "string"}, "language": {"type": "string"}, "dependencies": STRING_ARRAY,
        }, "required": ["filename", "code", "language", "dependencies"]}},
        "findings": STRING_ARRAY,
    },
    "required": ["summary", "files", "findings"],
}
COMPUTATION_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "code": {"type": "string"},
        "language": {"type": "string", "enum": ["python"]},
        "dependencies": STRING_ARRAY,
    },
    "required": ["summary", "code", "language", "dependencies"],
}
TESTING_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"}, "executed": {"type": "boolean"},
        "test_cases": {
            "type": "array", "maxItems": 12,
            "items": {"type": "object", "properties": {
                "name": {"type": "string"}, "scenario": {"type": "string"},
                "expected_result": {"type": "string"},
            }, "required": ["name", "scenario", "expected_result"]},
        },
    },
    "required": ["summary", "executed", "test_cases"],
}
DEPENDENCY_ASSUMPTIONS_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "dependencies": {"type": "array", "maxItems": 16, "items": {"type": "object", "properties": {
            "name": {"type": "string"}, "category": {"type": "string", "enum": ["external", "internal cross-file", "unresolved inconsistency"]}, "source_file": {"type": "string"}, "target_file": {"type": "string"}, "assumed_behavior": {"type": "string"},
            "verification_status": {"type": "string", "enum": ["not verified by execution"]},
        }, "required": ["name", "category", "source_file", "target_file", "assumed_behavior", "verification_status"]}},
    },
    "required": ["summary", "dependencies"],
}
EDGE_CASE_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "edge_cases": {"type": "array", "maxItems": 20, "items": {"type": "object", "properties": {
            "description": {"type": "string"}, "file": {"type": "string"}, "cross_file": {"type": "boolean"}, "why_it_matters": {"type": "string"},
            "inspection_status": {"type": "string", "enum": ["appears handled", "appears unhandled", "unclear from inspection"]},
        }, "required": ["description", "file", "cross_file", "why_it_matters", "inspection_status"]}},
    },
    "required": ["summary", "edge_cases"],
}
CODE_REVIEW_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "findings": {
            "type": "array", "maxItems": 12,
            "items": {"type": "object", "properties": {
                "specific_issue": {"type": "string"}, "category": {"type": "string", "enum": ["single-file", "cross-file"]}, "file": {"type": "string"}, "why_it_matters": {"type": "string"},
                "manual_verification_or_fix": {"type": "string"},
            }, "required": ["specific_issue", "category", "file", "why_it_matters", "manual_verification_or_fix"]},
        },
    },
    "required": ["summary", "findings"],
}
DOCUMENTATION_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"}, "language": {"type": "string"},
        "module_summary": {"type": "string"}, "files": {"type": "array", "maxItems": 3, "items": {"type": "object", "properties": {"filename": {"type": "string"}, "language": {"type": "string"}, "doc_block": {"type": "string"}, "usage_example": {"type": "string"}}, "required": ["filename", "language", "doc_block", "usage_example"]}},
    },
    "required": ["summary", "module_summary", "files"],
}
MIGRATION_ANALYSIS_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "local_dependencies": {"type": "array", "items": {"type": "string"}, "maxItems": 12},
        "risk_points": {"type": "array", "maxItems": 16, "items": {"type": "object", "properties": {
            "construct": {"type": "string"}, "risk": {"type": "string"}, "migration_approach": {"type": "string"},
        }, "required": ["construct", "risk", "migration_approach"]}},
    },
    "required": ["summary", "local_dependencies", "risk_points"],
}
BEHAVIOR_COMPARISON_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "verification_points": {"type": "array", "maxItems": 20, "items": {"type": "object", "properties": {
            "construct": {"type": "string"}, "possible_difference": {"type": "string"}, "manual_verification": {"type": "string"},
        }, "required": ["construct", "possible_difference", "manual_verification"]}},
    },
    "required": ["summary", "verification_points"],
}
MIGRATION_REPORT_SUMMARY_SCHEMA = {
    "type": "object",
    "properties": {"summary": {"type": "string"}},
    "required": ["summary"],
}
DATASET_SCHEMA = {
    "type": "array",
    "maxItems": 3,
    "items": {
        "type": "object",
        "properties": {
            "request_id": {"type": "string"},
            "title": {"type": "string"},
            "chart_type": {"type": "string", "enum": ["line", "bar"]},
            "x_label": {"type": "string"},
            "y_label": {"type": "string"},
            "unit": {"type": "string"},
            "series": {
                "type": "array", "maxItems": 5,
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "points": {
                            "type": "array", "maxItems": 30,
                            "items": {
                                "type": "object",
                                "properties": {"label": {"type": "string"}, "value": {"type": "number"}, "source_id": {"type": "string"}},
                                "required": ["label", "value", "source_id"],
                            },
                        },
                    },
                    "required": ["name", "points"],
                },
            },
        },
        "required": ["request_id", "title", "chart_type", "x_label", "y_label", "unit", "series"],
    },
}
TIMELINE_SCHEMA = {
    "type": "array", "maxItems": 3,
    "items": {
        "type": "object",
        "properties": {
            "request_id": {"type": "string"}, "title": {"type": "string"},
            "events": {"type": "array", "maxItems": 20, "items": {
                "type": "object",
                "properties": {"date": {"type": "string"}, "label": {"type": "string"}, "source_id": {"type": "string"}},
                "required": ["date", "label", "source_id"],
            }},
        },
        "required": ["request_id", "title", "events"],
    },
}
VISUAL_NOTES_SCHEMA = {
    "type": "array", "maxItems": 8,
    "items": {"type": "object", "properties": {
        "request_id": {"type": "string"}, "title": {"type": "string"},
        "status": {"type": "string", "enum": ["rendered", "omitted"]}, "reason": {"type": "string"},
    }, "required": ["request_id", "title", "status", "reason"]},
}


def _final_response_schema(activity_id: str | None) -> dict:
    common = {"title": {"type": "string"}, "sources": STRING_ARRAY}
    if activity_id == "planning-strategy":
        properties = {
            **common,
            "objective": {"type": "string"}, "known_constraints": STRING_ARRAY,
            "assumptions": STRING_ARRAY, "recommended_approach": {"type": "string"},
            "options": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "benefit": {"type": "string"}, "tradeoff": {"type": "string"}}, "required": ["name", "benefit", "tradeoff"]}},
            "risks": {"type": "array", "items": {"type": "object", "properties": {"risk": {"type": "string"}, "mitigation": {"type": "string"}}, "required": ["risk", "mitigation"]}},
            "roadmap": {"type": "array", "items": {"type": "object", "properties": {"phase": {"type": "string"}, "actions": STRING_ARRAY, "owner": {"type": "string"}, "success_metric": {"type": "string"}}, "required": ["phase", "actions", "owner", "success_metric"]}},
            "datasets": DATASET_SCHEMA, "timelines": TIMELINE_SCHEMA, "visual_notes": VISUAL_NOTES_SCHEMA, "open_questions": STRING_ARRAY,
        }
    elif activity_id == "software-development":
        properties = {**common, "summary": {"type": "string"}, "design_decisions": STRING_ARRAY, "changes": STRING_ARRAY, "tests": STRING_ARRAY, "review_findings": STRING_ARRAY, "run_instructions": STRING_ARRAY, "limitations": STRING_ARRAY}
    else:
        properties = {**common, "executive_summary": {"type": "string"}, "findings": {"type": "array", "items": {"type": "object", "properties": {"finding": {"type": "string"}, "evidence": {"type": "string"}, "confidence": {"type": "string", "enum": ["low", "medium", "high"]}}, "required": ["finding", "evidence", "confidence"]}}, "datasets": DATASET_SCHEMA, "timelines": TIMELINE_SCHEMA, "visual_notes": VISUAL_NOTES_SCHEMA, "recommendations": STRING_ARRAY, "limitations": STRING_ARRAY, "open_questions": STRING_ARRAY}
    return {"type": "object", "properties": properties, "required": list(properties)}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def detect_visual_requests(prompt: str) -> list[dict]:
    value = prompt.lower()
    patterns = (
        ("pricing-comparison", "Pricing comparison chart", "comparison_chart", r"\b(?:pricing|price|cost)[/\w -]{0,25}(?:comparison )?(?:chart|graph)\b|\b(?:comparison )?(?:chart|graph)[/\w -]{0,25}(?:pricing|price|cost)\b"),
        ("funding-valuation", "Funding and valuation comparison chart", "comparison_chart", r"\b(?:funding|valuation)[/\w -]{0,35}(?:chart|graph|comparison)\b|\b(?:comparison )?(?:chart|graph)[/\w -]{0,25}(?:funding|valuation)\b"),
        ("release-timeline", "Release timeline", "timeline", r"\b(?:release|launch|model)[/\w -]{0,30}\btimeline\b"),
        ("risk-matrix", "Risk matrix", "risk_matrix", r"\brisk[- ]?matrix\b"),
        ("gantt", "Gantt chart", "gantt", r"\bgantt(?: chart)?\b"),
    )
    requests: list[dict] = []
    for request_id, title, visual_type, pattern in patterns:
        if re.search(pattern, value):
            requests.append({"request_id": request_id, "title": title, "visual_type": visual_type})
    if not requests and re.search(r"\b(chart|graph|timeline|visuali[sz]ation)\b", value):
        visual_type = "timeline" if "timeline" in value else "comparison_chart" if "comparison" in value else "unspecified"
        requests.append({"request_id": "requested-visual", "title": "Requested visualization", "visual_type": visual_type})
    return requests


def detect_visual_requirement(prompt: str) -> dict:
    requests = detect_visual_requests(prompt)
    return {
        "visual_requested": bool(requests),
        "visual_type": requests[0]["visual_type"] if requests else None,
        "visual_requests": requests,
    }


def _agents_for(task: Task) -> list[str]:
    defaults = list(ACTIVITY_PIPELINES.get(task.activity_id or "", ()))
    if task.agent_selection != "manual":
        return defaults
    selected = set(task.selected_agents or [])
    return [agent_id for agent_id in defaults if agent_id in selected]


def _default_steps(task: Task) -> list[dict]:
    return [
        {
            "agent_id": agent_id,
            "title": AGENTS[agent_id].name.replace(" Agent", ""),
            "description": AGENTS[agent_id].description,
        }
        for agent_id in _agents_for(task)
    ]


def _dataset_profile(documents: list[TaskDocument]) -> dict:
    profiles = [document.structured_metadata for document in documents if document.structured_metadata]
    if len(profiles) != 1:
        raise ValueError("Data Analysis & Insights requires exactly one parsed CSV or XLSX dataset.")
    return profiles[0]


def _profile_summary(document: TaskDocument) -> str:
    profile = document.structured_metadata or {}
    columns = ", ".join(f"{item.get('name')} ({item.get('inferred_type')})" for item in profile.get("columns", []))
    return f"{document.filename} contains {profile.get('row_count', 0):,} rows and {profile.get('column_count', 0)} columns: {columns}."


def _sandbox_payload(result: SandboxResult) -> dict:
    return {
        "stdout": result.stdout, "stderr": result.stderr, "exit_code": result.exit_code,
        "timed_out": result.timed_out, "error": result.error,
        "output_files": [
            {"filename": name, "content_type": "image/png" if name.lower().endswith(".png") else "application/octet-stream", "base64": base64.b64encode(content).decode("ascii")}
            for name, content in result.output_files.items()
        ],
    }


def _analysis_report(task: Task, prior_outputs: list[dict]) -> tuple[str, dict]:
    computation = next((item["data"] for item in prior_outputs if item["agent_id"] == "computation"), {})
    insight = next((item["data"] for item in prior_outputs if item["agent_id"] == "insight-generation"), {})
    execution = computation.get("execution", {})
    succeeded = execution.get("exit_code") == 0 and not execution.get("timed_out") and not execution.get("error")
    lines = [f"# {task.title}", "", "## Computed results"]
    if succeeded:
        lines.extend(["", "The following values were produced by isolated code execution:", "", "```text", str(execution.get("stdout") or "No textual metrics were emitted."), "```"])
    else:
        reason = execution.get("error") or execution.get("stderr") or "The sandbox did not produce a successful result."
        lines.extend(["", f"Could not be computed: {str(reason).strip()}"])
    lines.extend(["", "## Insights", "", str(insight.get("summary") or "No interpretation was generated.")])
    for finding in insight.get("findings", []):
        lines.append(f"- {finding}")
    artifacts = execution.get("output_files", []) if succeeded else []
    if artifacts:
        lines.extend(["", "## Generated charts", "", "Charts produced from the uploaded dataset are shown below and included in downloads."])
    elif detect_visual_requirement(task.prompt)["visual_requested"]:
        lines.extend(["", "## Requested visualization", "", "Chart requested but not included: the sandbox did not produce a verified chart image."])
    return "\n".join(lines), {"sandbox_execution": execution, "sandbox_artifacts": artifacts}


def _event(db, run_id: UUID, event_type: str, **payload) -> None:
    db.add(ExecutionEvent(run_id=run_id, event_type=event_type, payload=payload))


async def prepare_task(task_id: UUID) -> None:
    with SessionLocal() as db:
        task = db.get(Task, task_id)
        if task is None or task.status == "cancelled":
            return
        try:
            documents = db.scalars(select(TaskDocument).where(TaskDocument.task_id == task.id)).all()
            visual_requirement = detect_visual_requirement(task.prompt)
            cross_file_check: dict = {"files": [], "internal_dependencies": [], "external_dependencies": [], "inconsistencies": []}
            if task.activity_id == "data-analysis":
                _dataset_profile(documents)
                document_context = "\n\n".join(_profile_summary(doc) for doc in documents if doc.structured_metadata)
            elif task.activity_id == "code-migration":
                if len(documents) != 1 or (documents[0].structured_metadata or {}).get("kind") != "source_code":
                    raise ValueError("Code Migration Assistant requires exactly one supported source-code file.")
                notice = (documents[0].structured_metadata or {}).get("cross_file_notice")
                document_context = f"Filename: {documents[0].filename}\nLocal dependency notice: {notice or 'No local imports detected.'}\nSource:\n{documents[0].extracted_text[:12000]}"
            elif task.activity_id == "software-development" and documents:
                cross_file_check = analyze_source_unit([{"filename": doc.filename, "code": doc.extracted_text} for doc in documents])
                document_context = "\n\n".join(f"FILE {doc.filename}:\n{doc.extracted_text[:10000]}" for doc in documents)
                document_context += f"\n\nCross-file consistency check:\n{json.dumps(cross_file_check, ensure_ascii=False)}"
            else:
                document_context = "\n\n".join(
                    f"Document: {doc.filename}\n{doc.extracted_text[:5000]}" for doc in documents
                )
            try:
                migration_rules = "" if task.activity_id != "code-migration" else """
For code migration, establish source language/framework/version, target language/framework/version, single-file scope, and behavior that must be preserved. Ask only what the request or file does not already establish. If the user requests a whole-project migration, state that current scope is one file and ask them to select one file."""
                response = await ollama.generate_json(
                    f"""User request:\n{task.prompt}\n\nActivity: {task.activity_id}
Attached context:\n{document_context or 'None'}
Explicit task requirements:\n{json.dumps(visual_requirement)}

Return JSON with exactly this shape:
{{"questions": ["only genuinely necessary question"], "plan_notes": "short planning note"}}
Ask zero to three concise questions. Do not ask for information already supplied. Use an empty questions array when execution can proceed safely.
{migration_rules}""",
                    system="You are OrchestAI's clarification agent. Return only valid JSON.",
                    model=settings.clarification_model_migration if task.activity_id == "code-migration" else None,
                    max_tokens=220,
                    response_schema=CLARIFICATION_SCHEMA,
                )
                questions = response.get("questions", [])
            except (httpx.HTTPError, ValueError, KeyError) as error:
                logger.warning("Clarification generation failed for task %s; using plan fallback: %s", task.id, type(error).__name__)
                questions = []
            if not isinstance(questions, list):
                questions = []
            if task.activity_id == "code-migration":
                notice = (documents[0].structured_metadata or {}).get("cross_file_notice")
                if notice:
                    questions = [f"{notice} Confirm that you want to proceed with this single-file limitation.", *questions]
            ocr_warnings = [
                f"OCR extraction confidence was low for {document.filename}. Please confirm that the extracted document is readable enough to use, or upload a clearer scan."
                for document in documents
                if (document.structured_metadata or {}).get("ocr_used") and (document.structured_metadata or {}).get("ocr_low_confidence")
            ]
            questions = [*ocr_warnings, *questions]
            if task.activity_id == "software-development" and cross_file_check["inconsistencies"]:
                warnings = [f"{item['message']} Please confirm this is intentional or update the uploaded files." for item in cross_file_check["inconsistencies"]]
                questions = [*warnings, *questions]
            db.execute(delete(ClarificationQuestion).where(ClarificationQuestion.task_id == task.id))
            for question in questions[:3]:
                if isinstance(question, str) and question.strip():
                    db.add(ClarificationQuestion(task_id=task.id, question=question.strip()[:2000]))

            steps = _default_steps(task)
            if not steps:
                raise ValueError("The selected activity has no executable agents.")
            steps[0]["task_spec"] = {**visual_requirement, "cross_file_check": cross_file_check}
            plan = db.scalar(select(ExecutionPlan).where(ExecutionPlan.task_id == task.id))
            if plan is None:
                plan = ExecutionPlan(task_id=task.id, steps=steps)
                db.add(plan)
            else:
                plan.steps = steps
                plan.status = "draft"
                plan.approved_at = None
            task.status = "waiting_for_input" if questions else "waiting_for_approval"
            db.commit()
        except Exception:
            logger.exception("Task preparation failed for task %s.", task.id)
            task.status = "failed"
            db.commit()


def _agent_prompt(task: Task, step: dict, prior_outputs: list[dict], answers: list[ClarificationQuestion], documents: list[TaskDocument], web_sources: list[TaskSource]) -> str:
    context_limit = 24000 if task.activity_id in {"software-development", "code-migration"} else 8000
    context = "\n\n".join(
        f"{item['agent_id']}: {json.dumps(item['data'], ensure_ascii=False)}" for item in prior_outputs[-4:]
    )[-context_limit:]
    clarifications = "\n".join(f"- {q.question}: {q.answer}" for q in answers) or "None"
    attachments = "\n\n".join(
        f"DATASET PROFILE {d.filename}:\n{_profile_summary(d)}" if task.activity_id == "data-analysis" and d.structured_metadata else f"SOURCE {d.filename}:\n{d.extracted_text[:16000 if task.activity_id == 'code-migration' else 3000]}"
        for d in documents
    ) or "None"
    retrieved = "\n\n".join(f"SOURCE {source.id}: {source.title}\nURL: {source.url}\n{(source.excerpt or '')[:3000]}" for source in web_sources) or "None"
    testing_rule = (
        "You cannot execute code. Never claim tests passed. Provide test cases and label execution status as not_run."
        if step["agent_id"] == "testing" else ""
    )
    return f"""Original request:\n{task.prompt}
Activity: {task.activity_id}
Clarification answers:\n{clarifications}
Attached documents:\n{attachments}
Retrieved web sources:\n{retrieved}
Prior agent outputs:\n{context or 'None'}

Your step: {step['title']}
Responsibility: {step.get('description', '')}
{testing_rule}

Return only JSON with this exact shape:
{{"summary":"brief contribution","findings":["maximum five concise findings"],"assumptions":["only explicitly labelled assumptions"],"citations":["uploaded filename only"]}}

Rules:
- Never invent budgets, dates, team sizes, metrics, technologies, facts, URLs, or citations.
- Information is established only when present in the request, clarification answers, or an attached SOURCE.
- Put an unavoidable inference in assumptions; otherwise put the missing detail in findings as an open question.
- citations may contain only exact SOURCE identifiers or filenames shown above. If there are no sources, return an empty list.
- Keep the entire response compact for the next agent. Do not use Markdown inside JSON."""


def _normalise_agent_data(value: dict, allowed_sources: set[str]) -> dict:
    def strings(key: str, limit: int) -> list[str]:
        items = value.get(key, [])
        if not isinstance(items, list):
            return []
        return [str(item).strip()[:600] for item in items if str(item).strip()][:limit]

    citations = [item for item in strings("citations", 5) if item in allowed_sources]
    return {
        "summary": str(value.get("summary", "")).strip()[:1200],
        "findings": strings("findings", 5),
        "assumptions": strings("assumptions", 3),
        "citations": citations,
    }


def _normalise_coding_data(value: dict) -> dict:
    code = str(value.get("code") or "").strip()
    filename = str(value.get("filename") or "").strip()
    language = str(value.get("language") or "text").strip().lower()
    if not code or not filename:
        raise ValueError("Coding Agent did not return the required complete code and filename.")
    return {
        "summary": str(value.get("summary") or "Implementation proposed.").strip()[:1200],
        "filename": filename[:240], "code": code[:30000], "language": language[:40],
        "dependencies": [str(item).strip()[:160] for item in _list(value.get("dependencies"), 12) if str(item).strip()],
        "findings": [str(item).strip()[:600] for item in _list(value.get("findings"), 12) if str(item).strip()],
    }


def _normalise_multifile_coding_data(value: dict) -> dict:
    files = []
    for item in _list(value.get("files"), 3):
        if not isinstance(item, dict):
            continue
        normalized = _normalise_coding_data({**item, "summary": value.get("summary"), "findings": []})
        files.append({key: normalized[key] for key in ("filename", "code", "language", "dependencies")})
    if not files:
        raise ValueError("Coding Agent did not return any complete source files.")
    return {"summary": str(value.get("summary") or "Implementation proposed.")[:1200], "files": files, "findings": [str(item)[:600] for item in _list(value.get("findings"), 12)]}


def _normalise_testing_data(value: dict) -> dict:
    cases = []
    for item in _list(value.get("test_cases"), 12):
        if isinstance(item, dict) and str(item.get("name") or "").strip():
            cases.append({
                "name": str(item.get("name")).strip()[:200],
                "scenario": str(item.get("scenario") or "").strip()[:1000],
                "expected_result": str(item.get("expected_result") or "").strip()[:1000],
            })
    if not cases:
        raise ValueError("Testing Agent did not return any proposed test cases.")
    return {"summary": str(value.get("summary") or "Test cases proposed.").strip()[:1200], "executed": False, "test_cases": cases}


def _normalise_dependency_assumptions(value: dict) -> dict:
    dependencies = []
    for item in _list(value.get("dependencies"), 16):
        if isinstance(item, dict) and str(item.get("name") or "").strip():
            dependencies.append({
                "name": str(item["name"]).strip()[:300],
                "category": str(item.get("category") or "external").strip().lower(),
                "source_file": str(item.get("source_file") or "All generated files").strip()[:255],
                "target_file": str(item.get("target_file") or "External dependency").strip()[:255],
                "assumed_behavior": str(item.get("assumed_behavior") or "").strip()[:1200],
                "verification_status": "not verified by execution",
            })
    return {"summary": str(value.get("summary") or "Dependency assumptions inspected.").strip()[:1200], "dependencies": dependencies}


def _normalise_edge_cases(value: dict) -> dict:
    edge_cases = []
    statuses = {"appears handled", "appears unhandled", "unclear from inspection"}
    for item in _list(value.get("edge_cases"), 20):
        if isinstance(item, dict) and str(item.get("description") or "").strip():
            status = str(item.get("inspection_status") or "unclear from inspection").strip().lower()
            edge_cases.append({
                "description": str(item["description"]).strip()[:500],
                "file": str(item.get("file") or "Module-wide").strip()[:255],
                "cross_file": bool(item.get("cross_file", False)),
                "why_it_matters": str(item.get("why_it_matters") or "").strip()[:1200],
                "inspection_status": status if status in statuses else "unclear from inspection",
            })
    if not edge_cases:
        raise ValueError("Edge Case Enumeration did not return any edge cases.")
    return {"summary": str(value.get("summary") or "Edge cases inspected.").strip()[:1200], "edge_cases": edge_cases}


def _normalise_review_data(value: dict) -> dict:
    findings = []
    for item in _list(value.get("findings"), 12):
        issue = str(item.get("specific_issue") or item.get("title") or "").strip() if isinstance(item, dict) else ""
        if issue:
            findings.append({
                "specific_issue": issue[:500],
                "category": "cross-file" if str(item.get("category")).lower() == "cross-file" else "single-file",
                "file": str(item.get("file") or "Module-wide").strip()[:255],
                "why_it_matters": str(item.get("why_it_matters") or item.get("description") or "").strip()[:1200],
                "manual_verification_or_fix": str(item.get("manual_verification_or_fix") or "Review and correct this issue manually.").strip()[:1200],
            })
    return {"summary": str(value.get("summary") or "Code review completed.").strip()[:1200], "findings": findings}


def _normalise_documentation(value: dict) -> dict:
    files = []
    for item in _list(value.get("files"), 3):
        if isinstance(item, dict) and str(item.get("doc_block") or "").strip() and str(item.get("usage_example") or "").strip():
            files.append({"filename": str(item.get("filename") or "source")[:255], "language": str(item.get("language") or "text")[:40], "doc_block": str(item["doc_block"])[:12000], "usage_example": str(item["usage_example"])[:8000]})
    if not files:
        raise ValueError("Documentation Generator must return documentation and an example for each file.")
    return {
        "summary": str(value.get("summary") or "Documentation generated from the proposed code.").strip()[:1200],
        "module_summary": str(value.get("module_summary") or "The generated files form one related module.").strip()[:2000],
        "files": files,
    }


def _uncovered_edge_case_gaps(edge_cases: list[dict], test_cases: list[dict]) -> list[dict]:
    def tokens(value: str) -> set[str]:
        return {token for token in re.findall(r"[a-z0-9]+", value.lower()) if len(token) > 2 and token not in {"input", "case", "should", "when", "with", "from", "that", "this"}}
    test_texts = [" ".join(str(item.get(key) or "") for key in ("name", "scenario", "expected_result")) for item in test_cases]
    gaps = []
    for edge in edge_cases:
        if edge.get("inspection_status") not in {"appears unhandled", "unclear from inspection"}:
            continue
        description = str(edge.get("description") or "")
        expected = tokens(description)
        covered = any(
            (expected and len(expected & tokens(test)) / len(expected) >= 0.4) or SequenceMatcher(None, description.lower(), test.lower()).ratio() >= 0.5
            for test in test_texts
        )
        if not covered:
            gaps.append(edge)
    return gaps


def _normalise_migration_analysis(value: dict) -> dict:
    risks = []
    for item in _list(value.get("risk_points"), 16):
        if isinstance(item, dict) and str(item.get("construct") or "").strip():
            risks.append({
                "construct": str(item["construct"]).strip()[:300],
                "risk": str(item.get("risk") or "").strip()[:1200],
                "migration_approach": str(item.get("migration_approach") or "").strip()[:1200],
            })
    dependencies = [str(item).strip()[:500] for item in _list(value.get("local_dependencies"), 12) if str(item).strip()]
    return {"summary": str(value.get("summary") or "Migration risks analyzed.").strip()[:1200], "local_dependencies": dependencies, "risk_points": risks}


def _normalise_behavior_comparison(value: dict, minimum_items: int) -> dict:
    points = []
    for item in _list(value.get("verification_points"), 20):
        if isinstance(item, dict) and str(item.get("construct") or "").strip():
            points.append({
                "construct": str(item["construct"]).strip()[:300],
                "possible_difference": str(item.get("possible_difference") or "").strip()[:1200],
                "manual_verification": str(item.get("manual_verification") or "").strip()[:1200],
            })
    if minimum_items and len(points) < minimum_items:
        raise ValueError("Behavior Comparison did not address every Migration Analysis risk point.")
    return {"summary": str(value.get("summary") or "Behavior comparison completed.").strip()[:1200], "verification_points": points}


def _migration_report_markdown(task: Task, summary: str, prior_outputs: list[dict], document: TaskDocument) -> str:
    by_agent = {item["agent_id"]: item.get("data", {}) for item in prior_outputs}
    analysis = by_agent.get("migration-analysis", {})
    migration = by_agent.get("code-migration", {})
    comparison = by_agent.get("behavior-comparison", {})
    if not migration.get("code"):
        raise ValueError("The migration report requires a complete translated source file.")
    metadata = document.structured_metadata or {}
    local_imports = metadata.get("local_imports", [])
    notice = metadata.get("cross_file_notice") or cross_file_notice(local_imports)
    verification_points = list(comparison.get("verification_points", []))
    if local_imports:
        verification_points = [
            item for item in verification_points
            if not ("local import" in f"{item.get('construct', '')} {item.get('possible_difference', '')}".lower() and "none" in f"{item.get('construct', '')} {item.get('possible_difference', '')}".lower())
        ]
        if not any(any(name.lower() in f"{item.get('construct', '')} {item.get('possible_difference', '')}".lower() for name in local_imports) for item in verification_points):
            names = ", ".join(local_imports)
            verification_points.append({
                "construct": f"Local project dependencies: {names}",
                "possible_difference": "These dependencies were not migrated and their target-language interfaces or side effects may differ.",
                "manual_verification": "Migrate or adapt the referenced project files, then run integration tests against their real interfaces.",
            })
    lines = [
        f"# {task.title}", "", summary,
        "", "**This migration was generated and reviewed by AI but not executed or tested. Review the flagged verification points below before relying on this code.**",
    ]
    if notice:
        lines.extend(["", "**This file depends on other local project files that were not included in this migration. Full correctness cannot be confirmed until those files are migrated and integrated.**"])
    lines.extend(["", "## Migration analysis", "", analysis.get("summary", "")])
    for item in analysis.get("risk_points", []):
        lines.extend([f"- **{item['construct']}** — {item['risk']}", f"  - Migration approach: {item['migration_approach']}"])
    lines.extend([
        "", "## Migrated code — not executed or tested", "",
        f"**File:** `{migration.get('filename')}`  ", f"**Language:** {migration.get('language')}  ",
        f"**Dependencies:** {', '.join(migration.get('dependencies', [])) or 'None'}", "",
        f"```{migration.get('language', '')}", migration["code"], "```",
        "", "## Manual behavior-verification checklist", "", comparison.get("summary", ""),
    ])
    for index, item in enumerate(verification_points, start=1):
        lines.extend([
            f"{index}. **{item['construct']}**",
            f"   - Possible difference: {item['possible_difference']}",
            f"   - Manually verify: {item['manual_verification']}",
        ])
    if notice:
        lines.extend(["", "## Cross-file limitation", "", notice])
    return "\n".join(lines).strip()


def _specialist_markdown(agent_id: str, data: dict) -> str:
    if agent_id == "coding":
        dependencies = ", ".join(data["dependencies"]) or "None"
        findings = [f"- {item}" for item in data["findings"]]
        return "\n".join([
            "### Coding Agent", data["summary"], "", f"**File:** `{data['filename']}`",
            f"**Language:** {data['language']}", f"**Dependencies:** {dependencies}", "",
            f"```{data['language']}", data["code"], "```",
            *(["", "**Implementation notes**", *findings] if findings else []),
        ])
    if agent_id == "testing":
        lines = ["### Testing Agent", data["summary"], "", "**Status: Proposed — not executed**"]
        for index, item in enumerate(data["test_cases"], start=1):
            lines.extend(["", f"{index}. **{item['name']}**", f"   - Scenario: {item['scenario']}", f"   - Expected: {item['expected_result']}"])
        return "\n".join(lines)
    lines = ["### Code Review Agent", data["summary"]]
    for item in data["findings"]:
        lines.extend(["", f"- **{item['specific_issue']}**", f"  - Why it matters: {item['why_it_matters']}", f"  - Manually verify or fix: {item['manual_verification_or_fix']}"])
    return "\n".join(lines)


def _software_report_data(task: Task, prior_outputs: list[dict]) -> dict:
    by_agent = {item["agent_id"]: item.get("data", {}) for item in prior_outputs}
    design = by_agent.get("design", {})
    coding = by_agent.get("coding", {})
    testing = by_agent.get("testing", {})
    review = by_agent.get("code-review", {})
    dependencies = by_agent.get("dependency-assumptions", {})
    edge_cases = by_agent.get("edge-case-enumeration", {})
    documentation = by_agent.get("documentation-generator", {})
    cross_file = by_agent.get("cross-file-consistency", {})
    files = [item for item in coding.get("files", []) if isinstance(item, dict) and item.get("code")]
    if not files:
        raise ValueError("The final software report cannot be completed without Coding Agent source code.")
    if not testing.get("test_cases"):
        raise ValueError("The final software report cannot be completed without proposed test cases.")
    return {
        "title": task.title, "summary": "Software design and code advisory deliverable. Code and tests are proposed and have not been executed.",
        "design_decisions": [item for item in [design.get("summary"), *design.get("findings", [])] if item],
        "implementation": {**coding, "files": files}, "cross_file_check": cross_file,
        "dependency_assumptions": dependencies.get("dependencies", []),
        "edge_cases": edge_cases.get("edge_cases", []), "test_cases": testing["test_cases"],
        "coverage_gaps": _uncovered_edge_case_gaps(edge_cases.get("edge_cases", []), testing["test_cases"]),
        "review_summary": review.get("summary", "Code review was not available."),
        "review_findings": review.get("findings", []),
        "documentation": documentation,
        "limitations": ["Generated code has not been executed or verified in a sandbox.", "All test cases are proposed and were not executed."],
        "sources": [],
    }


def _software_report_markdown(data: dict) -> str:
    implementation = data["implementation"]
    lines = [f"# {data['title']}", "", data["summary"], "", "## Design decisions"]
    lines.extend(f"- {item}" for item in data["design_decisions"])
    lines.extend(["", "## Proposed implementation — not executed"])
    for file in implementation["files"]:
        lines.extend(["", f"### `{file['filename']}`", f"**Language:** {file['language']}  ",
                      f"**Dependencies:** {', '.join(file['dependencies']) or 'None'}", "",
                      f"```{file['language']}", file["code"], "```"])
    cross_file = data.get("cross_file_check", {})
    lines.extend(["", "## Cross-file consistency"])
    compiler = cross_file.get("compiler_validation") or {}
    if compiler:
        lines.append(f"- **Compiler validation:** {compiler.get('status', 'unavailable')} ({compiler.get('tool') or compiler.get('language') or 'tool unavailable'})")
        lines.extend(f"  - {item}" for item in compiler.get("diagnostics", [])[:10])
    for item in cross_file.get("internal_dependencies", []):
        lines.append(f"- `{item['source_file']}` → `{item['target_file']}`: {', '.join(item.get('references', []))}")
    for item in cross_file.get("inconsistencies", []):
        lines.append(f"- **Unresolved:** {item['message']}")
    if not cross_file.get("internal_dependencies") and not cross_file.get("inconsistencies"):
        lines.append("- No cross-file references or unresolved inconsistencies were detected.")
    lines.extend(["", "## Dependency assumptions — not verified by execution"])
    for item in data["dependency_assumptions"]:
        location = " → ".join(part for part in [item.get("source_file"), item.get("target_file")] if part)
        lines.extend([f"- **{item['name']}** ({item.get('category', 'external')})",
                      *([f"  - Files: {location}"] if location else []),
                      f"  - Assumed behavior: {item['assumed_behavior']}", "  - Status: not verified by execution"])
    if not data["dependency_assumptions"]:
        lines.append("- No dependency assumptions were identified.")
    lines.extend(["", "## Edge Case Enumeration — inspection only"])
    for item in data["edge_cases"]:
        scope = "cross-file" if item.get("cross_file") else item.get("file", "single-file")
        lines.extend([f"- **{item['description']}** — {item['inspection_status']} ({scope})", f"  - Why it matters: {item['why_it_matters']}"])
    lines.extend(["", "## Proposed test cases — not executed"])
    for index, item in enumerate(data["test_cases"], start=1):
        lines.extend([f"{index}. **{item['name']}**", f"   - Scenario: {item['scenario']}", f"   - Expected result: {item['expected_result']}"])
    if data["coverage_gaps"]:
        lines.extend(["", "## Edge-case coverage gaps", "", "These unhandled or unclear cases are not covered by the proposed tests:"])
        lines.extend(f"- **{item['description']}** — {item['inspection_status']}" for item in data["coverage_gaps"])
    lines.extend(["", "## Code review checklist — inspection only", data["review_summary"]])
    for item in data["review_findings"]:
        lines.extend([f"- **{item['specific_issue']}** ({item.get('category', 'single-file')}: {item.get('file', 'project')})", f"  - Why it matters: {item['why_it_matters']}", f"  - Manually verify or fix: {item['manual_verification_or_fix']}"])
    documentation = data.get("documentation", {})
    if documentation.get("files"):
        lines.extend(["", "## Documentation Generator", documentation.get("summary", ""), "", documentation.get("module_summary", "")])
        for item in documentation["files"]:
            lines.extend(["", f"### `{item['filename']}`", f"```{item['language']}", item["doc_block"], "```", "", "**Usage example**", "", f"```{item['language']}", item["usage_example"], "```"])
    lines.extend(["", "## Limitations", *[f"- {item}" for item in data["limitations"]]])
    return "\n".join(lines).strip()


def _agent_markdown(agent_id: str, data: dict, source_catalog: dict[str, dict] | None = None) -> str:
    parts = [f"### {AGENTS[agent_id].name}", data["summary"]]
    if data["findings"]:
        parts.extend(["", "**Findings**", *[f"- {item}" for item in data["findings"]]])
    if data["assumptions"]:
        parts.extend(["", "**Assumptions requiring confirmation**", *[f"- {item}" for item in data["assumptions"]]])
    if data["citations"]:
        rendered_sources: list[str] = []
        for source_id in data["citations"]:
            source = (source_catalog or {}).get(source_id)
            if source is None:
                continue
            title = str(source.get("title") or "Source")
            rendered_sources.append(
                f"- [{title}]({source['url']})" if source.get("url") else f"- `{title}`"
            )
        if rendered_sources:
            parts.extend(["", "**Attached sources used**", *rendered_sources])
    return "\n".join(part for part in parts if part is not None).strip()


def _final_contract(activity_id: str | None) -> str:
    if activity_id == "planning-strategy":
        return """{"title":"...","objective":"...","known_constraints":["..."],"assumptions":["..."],"recommended_approach":"...","options":[{"name":"...","benefit":"...","tradeoff":"..."}],"risks":[{"risk":"...","mitigation":"..."}],"roadmap":[{"phase":"...","actions":["..."],"owner":"TBD if unspecified","success_metric":"TBD if unspecified"}],"datasets":[{"request_id":"exact requested visual id","title":"...","chart_type":"line|bar","x_label":"...","y_label":"...","unit":"...","series":[{"name":"...","points":[{"label":"competitor or period","value":1.0,"source_id":"exact SOURCE id"}]}]}],"timelines":[{"request_id":"exact requested visual id","title":"...","events":[{"date":"YYYY-MM-DD","label":"exact product/model name","source_id":"exact SOURCE id"}]}],"visual_notes":[{"request_id":"exact requested visual id","title":"...","status":"rendered|omitted","reason":"..."}],"open_questions":["..."],"sources":["exact SOURCE id"]}"""
    if activity_id == "software-development":
        return """{"title":"...","summary":"...","design_decisions":["..."],"changes":["..."],"tests":["not run unless real evidence exists"],"review_findings":["..."],"run_instructions":["..."],"limitations":["..."],"sources":["uploaded filename"]}"""
    return """{"title":"...","executive_summary":"...","findings":[{"finding":"...","evidence":"...","confidence":"low|medium|high"}],"datasets":[{"request_id":"exact requested visual id","title":"...","chart_type":"line|bar","x_label":"...","y_label":"...","unit":"...","series":[{"name":"...","points":[{"label":"2024","value":1.0,"source_id":"exact SOURCE id"}]}]}],"timelines":[{"request_id":"exact requested visual id","title":"...","events":[{"date":"YYYY-MM-DD","label":"exact product/model name","source_id":"exact SOURCE id"}]}],"visual_notes":[{"request_id":"exact requested visual id","title":"...","status":"rendered|omitted","reason":"..."}],"recommendations":["..."],"limitations":["..."],"open_questions":["..."],"sources":["exact SOURCE id"]}"""


def _list(value: object, limit: int = 8) -> list:
    return value[:limit] if isinstance(value, list) else []


def _normalise_datasets(value: object, allowed_sources: set[str]) -> list[dict]:
    datasets: list[dict] = []
    for dataset in _list(value, 3):
        if not isinstance(dataset, dict):
            continue
        series_values: list[dict] = []
        for series in _list(dataset.get("series"), 5):
            if not isinstance(series, dict):
                continue
            points: list[dict] = []
            for point in _list(series.get("points"), 30):
                if not isinstance(point, dict) or str(point.get("source_id")) not in allowed_sources:
                    continue
                try:
                    number = float(point.get("value"))
                except (TypeError, ValueError):
                    continue
                if number != number or abs(number) == float("inf"):
                    continue
                label = str(point.get("label") or "").strip()[:80]
                if label:
                    points.append({"label": label, "value": number, "source_id": str(point["source_id"])})
            if len(points) >= 2:
                series_values.append({"name": str(series.get("name") or "Series").strip()[:120], "points": points})
        if series_values:
            flattened = [point["value"] for series in series_values for point in series["points"]]
            request_id = str(dataset.get("request_id") or "").strip()[:80]
            title = str(dataset.get("title") or "Data visualization").strip()[:200]
            y_label = str(dataset.get("y_label") or "Value").strip()[:80]
            pricing_chart = "pric" in f"{request_id} {title}".lower()
            categorical_price_axis = pricing_chart and bool(re.search(r"\b(model|type|plan)\b", y_label, re.IGNORECASE)) and not bool(re.search(r"\b(price|cost|usd|amount)\b", y_label, re.IGNORECASE))
            if len(flattened) >= 2 and (set(flattened) in ({1.0}, {0.0}) or categorical_price_axis):
                continue
            datasets.append({
                "request_id": request_id,
                "title": title,
                "chart_type": "bar" if dataset.get("chart_type") == "bar" else "line",
                "x_label": str(dataset.get("x_label") or "Period").strip()[:80],
                "y_label": y_label,
                "unit": str(dataset.get("unit") or "").strip()[:40],
                "series": series_values,
            })
    return datasets


def _normalise_timelines(value: object, allowed_sources: set[str], source_catalog: dict[str, dict]) -> list[dict]:
    timelines: list[dict] = []
    for timeline in _list(value, 3):
        if not isinstance(timeline, dict):
            continue
        events: list[dict] = []
        for event in _list(timeline.get("events"), 20):
            if not isinstance(event, dict):
                continue
            source_id = str(event.get("source_id") or "")
            label, date = str(event.get("label") or "").strip()[:160], str(event.get("date") or "").strip()[:40]
            source = source_catalog.get(source_id)
            excerpt = str((source or {}).get("excerpt") or "")
            year = next(iter(re.findall(r"\b(?:19|20)\d{2}\b", date)), "")
            if source_id not in allowed_sources or not label or not year:
                continue
            if label.casefold() not in excerpt.casefold() or year not in excerpt:
                continue
            events.append({"date": date, "label": label, "source_id": source_id})
        if len(events) >= 2:
            events.sort(key=lambda item: item["date"])
            timelines.append({
                "request_id": str(timeline.get("request_id") or "").strip()[:80],
                "title": str(timeline.get("title") or "Timeline").strip()[:200], "events": events,
            })
    return timelines


def _resolve_visual_outputs(requirement: dict, data: dict) -> list[dict]:
    datasets, timelines = data.get("datasets") or [], data.get("timelines") or []
    resolved: list[dict] = []
    for request in requirement.get("visual_requests") or []:
        request_id = request["request_id"]
        matching_dataset = next((item for item in datasets if item.get("request_id") == request_id), None)
        matching_timeline = next((item for item in timelines if item.get("request_id") == request_id), None)
        if matching_dataset or matching_timeline:
            resolved.append({"request_id": request_id, "title": request["title"], "status": "rendered", "reason": "Rendered from verified source-backed data."})
        else:
            resolved.append({
                "request_id": request_id, "title": request["title"], "status": "omitted",
                "reason": "Insufficient verified, comparable data was available to render this visualization without placeholders or invented values.",
            })
    return resolved


def _final_markdown(activity_id: str | None, value: dict, allowed_sources: dict[str, dict]) -> str:
    title = str(value.get("title") or "OrchestAI result").strip()
    lines = [f"# {title}"]
    intro_key = "objective" if activity_id == "planning-strategy" else "summary" if activity_id == "software-development" else "executive_summary"
    if value.get(intro_key):
        lines.extend(["", str(value[intro_key]).strip()])

    def bullets(heading: str, key: str) -> None:
        items = _list(value.get(key))
        if items:
            lines.extend(["", f"## {heading}", *[f"- {str(item)}" for item in items]])

    if activity_id == "planning-strategy":
        bullets("Known constraints", "known_constraints")
        bullets("Assumptions requiring confirmation", "assumptions")
        if value.get("recommended_approach"):
            lines.extend(["", "## Recommended approach", str(value["recommended_approach"])])
        options = _list(value.get("options"), 5)
        if options:
            lines.extend(["", "## Options", "| Option | Benefit | Trade-off |", "|---|---|---|"])
            lines.extend(f"| {item.get('name','')} | {item.get('benefit','')} | {item.get('tradeoff','')} |" for item in options if isinstance(item, dict))
        risks = _list(value.get("risks"), 8)
        if risks:
            lines.extend(["", "## Risks and mitigations", "| Risk | Mitigation |", "|---|---|"])
            lines.extend(f"| {item.get('risk','')} | {item.get('mitigation','')} |" for item in risks if isinstance(item, dict))
        roadmap = _list(value.get("roadmap"), 8)
        if roadmap:
            lines.extend(["", "## Roadmap"])
            for item in roadmap:
                if isinstance(item, dict):
                    lines.extend(["", f"### {item.get('phase','Phase')}", *[f"- {action}" for action in _list(item.get('actions'), 6)], f"- **Owner:** {item.get('owner','TBD')}", f"- **Success metric:** {item.get('success_metric','TBD')}"])
        for dataset in _list(value.get("datasets"), 3):
            if not isinstance(dataset, dict):
                continue
            series = _list(dataset.get("series"), 5)
            labels = list(dict.fromkeys(str(point.get("label")) for item in series if isinstance(item, dict) for point in _list(item.get("points"), 30) if isinstance(point, dict)))
            if not labels:
                continue
            lines.extend(["", f"## {dataset.get('title', 'Data visualization')}"])
            lines.append("| Category | " + " | ".join(str(item.get("name") or "Series") for item in series if isinstance(item, dict)) + " |")
            lines.append("|---|" + "---|" * len(series))
            for label in labels:
                row = [label]
                for item in series:
                    values = {str(point.get("label")): point.get("value") for point in _list(item.get("points"), 30) if isinstance(point, dict)} if isinstance(item, dict) else {}
                    row.append(str(values.get(label, "—")))
                lines.append("| " + " | ".join(row) + " |")
    elif activity_id == "software-development":
        for heading, key in (("Design decisions", "design_decisions"), ("Changes", "changes"), ("Tests", "tests"), ("Review findings", "review_findings"), ("How to run", "run_instructions"), ("Limitations", "limitations")):
            bullets(heading, key)
    else:
        findings = _list(value.get("findings"), 8)
        if findings:
            lines.extend(["", "## Findings"])
            for item in findings:
                if isinstance(item, dict):
                    lines.extend(["", f"### {item.get('finding','Finding')}"])
        bullets("Recommendations", "recommendations")
        bullets("Limitations", "limitations")
        for dataset in _list(value.get("datasets"), 3):
            if not isinstance(dataset, dict):
                continue
            series = _list(dataset.get("series"), 5)
            labels = list(dict.fromkeys(str(point.get("label")) for item in series if isinstance(item, dict) for point in _list(item.get("points"), 30) if isinstance(point, dict)))
            if not labels:
                continue
            lines.extend(["", f"## {dataset.get('title', 'Data visualization')}"])
            lines.append("| Period | " + " | ".join(str(item.get("name") or "Series") for item in series if isinstance(item, dict)) + " |")
            lines.append("|---|" + "---|" * len(series))
            for label in labels:
                row = [label]
                for item in series:
                    values = {str(point.get("label")): point.get("value") for point in _list(item.get("points"), 30) if isinstance(point, dict)} if isinstance(item, dict) else {}
                    row.append(str(values.get(label, "—")))
                lines.append("| " + " | ".join(row) + " |")
    for timeline in _list(value.get("timelines"), 3):
        if not isinstance(timeline, dict) or not timeline.get("events"):
            continue
        lines.extend(["", f"## {timeline.get('title', 'Timeline')}", "| Date | Event |", "|---|---|"])
        lines.extend(f"| {event.get('date', '')} | {event.get('label', '')} |" for event in timeline["events"] if isinstance(event, dict))
    omitted_visuals = [note for note in _list(value.get("visual_notes"), 8) if isinstance(note, dict) and note.get("status") == "omitted"]
    if omitted_visuals:
        lines.extend(["", "## Requested visualizations"])
        for note in omitted_visuals:
            lines.append(f"- **{note.get('title', 'Requested chart')} omitted:** {note.get('reason', 'Verified data was unavailable.')}")
    bullets("Open questions", "open_questions")
    sources = [str(item) for item in _list(value.get("sources"), 10) if str(item) in allowed_sources]
    lines.extend(["", "## Sources"])
    if sources:
        for source_id in sources:
            source = allowed_sources[source_id]
            lines.append(f"- [{source['title']}]({source['url']})" if source.get("url") else f"- `{source['title']}`")
    else:
        lines.append("No registered source was verified as supporting a final claim; external claims remain unverified.")
    return "\n".join(lines).strip()


def _normalised_claim_text(value: str) -> str:
    return " ".join("".join(character.lower() if character.isalnum() else " " for character in value).split())


def _same_claim(left: str, right: str) -> bool:
    left_value, right_value = _normalised_claim_text(left), _normalised_claim_text(right)
    return left_value == right_value or SequenceMatcher(None, left_value, right_value).ratio() >= 0.9


def _authority_confidence_cap(source_refs: list[str], source_catalog: dict[str, dict]) -> float:
    authorities = {source_catalog.get(str(ref), {}).get("authority", "secondary") for ref in source_refs}
    if not authorities:
        return 0.0
    if authorities <= {"aggregator"}:
        return 0.45
    if authorities <= {"aggregator", "secondary"}:
        return 0.7
    return 1.0


PRODUCT_PATTERNS = (
    r"\bGPT(?:[- ][A-Za-z0-9][A-Za-z0-9.-]*)(?:\s+(?:mini|nano|turbo|pro|max))?\b",
    r"\bClaude\s+(?:Opus|Sonnet|Haiku)(?:\s+\d+(?:\.\d+)?)?\b",
    r"\b(?:Grok|Gemini|Llama|Mistral|Qwen)\s*[- ]?\s*\d[A-Za-z0-9.-]*(?:\s+(?:mini|nano|turbo|pro|max))?\b",
    r"\b(?:Cody|Cursor|Tabnine)\s+(?:Enterprise|Business|Pro|Teams?|Free)\b",
    r"\bGitHub\s+Copilot(?:\s+(?:Enterprise|Business|Pro|Free))?\b",
)


def _named_products(text: str) -> list[str]:
    normalized = re.sub(r"[‐‑‒–—−]", "-", text)
    values = [match.group(0).strip() for pattern in PRODUCT_PATTERNS for match in re.finditer(pattern, normalized, re.IGNORECASE)]
    return list(dict.fromkeys(value.casefold() for value in values))


def _money_facts(text: str) -> list[str]:
    values = re.findall(r"[$€£₹]\s*\d+(?:[.,]\d+)?\s*(?:[kmb]|million|billion)?", text, re.IGNORECASE)
    return [re.sub(r"[\s,]", "", value.casefold()) for value in values]


OFFICIAL_PRODUCT_HOSTS = {
    "gpt": ("openai.com",), "claude": ("anthropic.com",), "grok": ("x.ai",),
    "gemini": ("google.com",), "llama": ("meta.com",), "cody": ("sourcegraph.com",),
    "cursor": ("cursor.com",), "github copilot": ("github.com",), "tabnine": ("tabnine.com",),
}


def _is_products_official_source(products: list[str], source: dict) -> bool:
    hostname = (urlparse(str(source.get("url") or "")).hostname or "").lower().removeprefix("www.")
    if not products or not hostname:
        return False
    expected: set[str] = set()
    for product in products:
        family = next((name for name in OFFICIAL_PRODUCT_HOSTS if product.startswith(name)), None)
        if family:
            expected.update(OFFICIAL_PRODUCT_HOSTS[family])
    return bool(expected) and any(hostname == domain or hostname.endswith(f".{domain}") for domain in expected)


def _deterministic_claim_review(claim: Claim, source_catalog: dict[str, dict]) -> dict | None:
    sources = [source_catalog.get(str(ref)) for ref in claim.source_refs]
    sources = [source for source in sources if source]
    if not sources:
        return {"claim_id": str(claim.id), "status": "unsupported", "confidence": 0,
                "reason": "No relevant source was found for this claim."}
    products = _named_products(claim.text)
    combined = "\n".join(str(source.get("excerpt") or "") for source in sources).casefold()
    missing = [product for product in products if product not in combined]
    if missing:
        return {"claim_id": str(claim.id), "status": "unsupported", "confidence": 0,
                "reason": f"Product name not found verbatim in attached sources: {', '.join(missing)}."}
    money = _money_facts(claim.text)
    if money:
        for source in sources:
            if not _is_products_official_source(products, source):
                continue
            excerpt = re.sub(r"[\s,]", "", str(source.get("excerpt") or "").casefold())
            if all(value in excerpt for value in money) and all(product in excerpt for product in products):
                return {"claim_id": str(claim.id), "status": "verified", "confidence": 0.95,
                        "reason": "Exact product name and stated price appear on the subject's official source page."}
    if all(len(str(source.get("excerpt") or "").strip()) < 80 for source in sources):
        return {"claim_id": str(claim.id), "status": "unsupported", "confidence": 0,
                "reason": "Attached source excerpts were too short for verification."}
    return None


def _record_claims(
    db, task_id: UUID, agent_id: str, data: dict, task_prompt: str,
    source_catalog: dict[str, dict], candidate_source_ids: list[str] | None = None,
) -> list[str]:
    claim_ids: list[str] = []
    existing_claims = list(db.scalars(select(Claim).where(Claim.task_id == task_id)))
    for finding in data.get("findings", []):
        text = str(finding)[:4000]
        candidates = list(dict.fromkeys([*data.get("citations", []), *(candidate_source_ids or [])]))
        source_refs = select_claim_sources(task_prompt, text, candidates, source_catalog, limit=4)
        duplicate = next((claim for claim in existing_claims if _same_claim(claim.text, text)), None)
        if duplicate is not None:
            duplicate.source_refs = select_claim_sources(
                task_prompt, duplicate.text, [*duplicate.source_refs, *source_refs], source_catalog, limit=4,
            )
            claim_ids.append(str(duplicate.id))
            continue
        claim = Claim(
            id=uuid4(), task_id=task_id, created_by_agent=agent_id,
            text=text, confidence=0.5, status="unverified",
            parent_claim_ids=[], source_refs=source_refs,
        )
        db.add(claim)
        existing_claims.append(claim)
        claim_ids.append(str(claim.id))
    return claim_ids


def _persist_retrieved_sources(db, task: Task, items) -> list[TaskSource]:
    stored: list[TaskSource] = []
    for item in items:
        existing = db.scalar(select(TaskSource).where(TaskSource.task_id == task.id, TaskSource.url == item.url))
        if existing is None:
            existing = TaskSource(
                task_id=task.id, url=item.url, title=item.title, excerpt=item.excerpt,
                provider=item.provider, content_hash=item.content_hash,
                relevance_score=item.relevance_score, retrieved_at=_now(),
            )
            db.add(existing)
            db.flush()
        stored.append(existing)
    return stored


async def _search_distinct_queries(task_prompt: str, queries: list[str], limit: int = 16):
    batches = []
    for query in queries:
        try:
            batches.append(await retrieval.search(query, full_text=True))
        except httpx.HTTPError as error:
            logger.warning("Exa query failed (%s): %s", type(error).__name__, query[:160])
            batches.append([])
        # Exa may rate-limit bursts of independent searches. A small pacing
        # delay preserves the distinct-query strategy without losing all data.
        await asyncio.sleep(0.2)
    relevant = filter_relevant_sources(task_prompt, [source for batch in batches for source in batch])
    return rank_sources(relevant, limit=limit)


async def _competitor_search_names(task: Task) -> list[str]:
    try:
        value = await ollama.generate_json(
            f"""User's competitive/product research request:\n{task.prompt}

Identify up to five direct competitor brand/company names solely for constructing official-site pricing searches. Do not provide analysis or assert that a company is currently active; search will verify it. Return only JSON.""",
            system="You create concise market-research search plans. Return only valid JSON.",
            max_tokens=180,
            response_schema=COMPETITOR_SEARCH_SCHEMA,
        )
    except (httpx.HTTPError, ValueError, KeyError):
        return []
    return [str(name).strip()[:120] for name in _list(value.get("competitors"), 5) if str(name).strip()]


async def execute_task(task_id: UUID, run_id: UUID, resume_from: int = 1, previous_run_id: UUID | None = None) -> None:
    with SessionLocal() as db:
        task = db.get(Task, task_id)
        run = db.get(TaskRun, run_id)
        if task is None or run is None:
            return
        plan = db.scalar(select(ExecutionPlan).where(ExecutionPlan.task_id == task.id))
        if plan is None or plan.status != "approved":
            run.status = "failed"
            run.error = "An approved execution plan is required."
            task.status = "failed"
            db.commit()
            return
        try:
            task.status = "running"
            run.status = "running"
            run.started_at = _now()
            if resume_from <= 1:
                # A full rerun is a fresh evidence pass. A failed-step retry keeps
                # the evidence and completed outputs that the failed step consumed.
                db.execute(delete(Claim).where(Claim.task_id == task.id))
                db.execute(delete(TaskSource).where(TaskSource.task_id == task.id, TaskSource.provider == "exa"))
            _event(db, run.id, "run_started", task_id=str(task.id), steps=len(plan.steps), resume_from=resume_from)
            db.commit()

            answers = db.scalars(select(ClarificationQuestion).where(ClarificationQuestion.task_id == task.id)).all()
            documents = db.scalars(select(TaskDocument).where(TaskDocument.task_id == task.id)).all()
            cross_file_check = analyze_source_unit([{"filename": doc.filename, "code": doc.extracted_text} for doc in documents]) if task.activity_id == "software-development" and documents else {"files": [], "internal_dependencies": [], "external_dependencies": [], "inconsistencies": []}
            if task.activity_id == "software-development" and documents:
                cross_file_check["compiler_validation"] = await asyncio.to_thread(
                    validate_source_unit,
                    [{"filename": doc.filename, "code": doc.extracted_text} for doc in documents],
                )
                _event(db, run.id, "compiler_validation_completed", **cross_file_check["compiler_validation"])
            web_sources = list(db.scalars(select(TaskSource).where(TaskSource.task_id == task.id)))
            visual_requirement = detect_visual_requirement(task.prompt)
            _event(db, run.id, "task_requirements_captured", **visual_requirement)
            if resume_from <= 1 and task.activity_id in {"research-report", "planning-strategy"} and retrieval.enabled:
                try:
                    pricing_requested = any(item.get("request_id") == "pricing-comparison" for item in visual_requirement.get("visual_requests", []))
                    competitors = await _competitor_search_names(task) if task.activity_id == "planning-strategy" or pricing_requested else []
                    queries = build_planning_search_queries(task.prompt, competitors) if task.activity_id == "planning-strategy" else build_search_queries(task.prompt)
                    if pricing_requested:
                        year = next(iter(re.findall(r"\b(?:19|20)\d{2}\b", task.prompt)), "2026")
                        queries.extend(f"{name} official pricing plans {year}" for name in competitors)
                        queries = list(dict.fromkeys(queries))
                    retrieved = await _search_distinct_queries(task.prompt, queries)
                    first_round = _persist_retrieved_sources(db, task, retrieved)
                    web_sources = list(db.scalars(select(TaskSource).where(TaskSource.task_id == task.id)))
                    refined = False
                    if needs_numeric_evidence(task.prompt) and not has_usable_numeric_evidence(retrieved):
                        subject = queries[0]
                        refinement = f"{subject} downloadable historical numerical dataset table CSV exact values"
                        refined_queries = [
                            refinement, f"{subject} official statistics by year",
                            f"{subject} source data for chart",
                        ]
                        refined_sources = await _search_distinct_queries(task.prompt, refined_queries, limit=10)
                        _persist_retrieved_sources(db, task, refined_sources)
                        web_sources = list(db.scalars(select(TaskSource).where(TaskSource.task_id == task.id)))
                        refined = True
                    _event(
                        db, run.id, "retrieval_completed", sources=len(web_sources),
                        new_sources=len(first_round), query_count=len(queries), queries=queries, competitors=competitors,
                        refined_queries=refined_queries if refined else [], refined=refined,
                        refreshed=bool(web_sources), provider=settings.search_provider,
                    )
                    db.commit()
                except httpx.HTTPError as error:
                    _event(db, run.id, "retrieval_failed", error=type(error).__name__)
                    db.commit()
            source_catalog = {
                document.filename: {"title": document.filename, "url": None, "provider": "upload", "excerpt": document.extracted_text, "authority": "primary"}
                for document in documents
            }
            source_catalog.update({
                str(source.id): {
                    "title": source.title, "url": source.url, "provider": source.provider,
                    "excerpt": source.excerpt, "authority": source_authority(source.title, source.url or ""),
                }
                for source in web_sources
            })
            allowed_source_ids = set(source_catalog)
            prior_outputs: list[dict] = []
            retry_attempt = 1
            if previous_run_id is not None and resume_from > 1:
                completed_steps = list(db.scalars(
                    select(AgentStepRun).where(
                        AgentStepRun.run_id == previous_run_id,
                        AgentStepRun.status == "completed",
                        AgentStepRun.position < resume_from,
                    ).order_by(AgentStepRun.position)
                ))
                for completed in completed_steps:
                    if completed.output:
                        prior_outputs.append(completed.output)
                    db.add(AgentStepRun(
                        run_id=run.id, agent_id=completed.agent_id, position=completed.position,
                        status="completed", attempt=completed.attempt, output=completed.output,
                        started_at=completed.started_at, completed_at=completed.completed_at,
                    ))
                previous_failed = db.scalar(select(AgentStepRun).where(AgentStepRun.run_id == previous_run_id, AgentStepRun.position == resume_from).order_by(AgentStepRun.attempt.desc()))
                retry_attempt = (previous_failed.attempt + 1) if previous_failed else 2
                _event(db, run.id, "completed_steps_restored", count=len(completed_steps), previous_run_id=str(previous_run_id))
                db.commit()
            for position, step in enumerate(plan.steps, start=1):
                if position < resume_from:
                    continue
                task = db.get(Task, task_id)
                if task is None or task.status == "cancelled":
                    run.status = "cancelled"
                    _event(db, run.id, "run_cancelled", position=position)
                    db.commit()
                    return
                agent_id = step["agent_id"]
                migration_models = {
                    "clarification": settings.clarification_model_migration,
                    "migration-analysis": settings.migration_analysis_model,
                    "code-migration": settings.code_migration_model,
                    "behavior-comparison": settings.behavior_comparison_model,
                    "report": settings.report_model_migration,
                }
                selected_model = migration_models.get(agent_id, settings.general_model) if task.activity_id == "code-migration" else settings.analysis_model if agent_id == "computation" else settings.coding_model if agent_id in {"coding", "testing"} else settings.general_model
                step_run = AgentStepRun(
                    run_id=run.id, agent_id=agent_id, position=position,
                    status="running", attempt=retry_attempt if position == resume_from else 1, started_at=_now(),
                )
                db.add(step_run)
                run.current_step = position
                _event(db, run.id, "step_started", agent_id=agent_id, position=position)
                db.commit()

                is_final = position == len(plan.steps)
                prompt = _agent_prompt(task, step, prior_outputs, answers, documents, web_sources)
                if task.activity_id == "planning-strategy" and agent_id in {"research", "analysis"}:
                    prompt += """

Strategy research depth requirements:
- Surface recent competitor disruptions, operational problems, pricing changes, and strategy or leadership shifts.
- Look for retention, churn, cohort behavior, customer acquisition, margin, and unit-economics evidence—not market share alone.
- Name the decision each important fact changes. Preserve material operational/news signals for Option Generation.
- Prefer official company pages, filings, established market-research firms, and financial/business press over roundup sites."""
                if agent_id == "cross-file-consistency":
                    data = {"summary": f"Checked {len(cross_file_check['files'])} uploaded source file(s).", **cross_file_check}
                    lines = ["### Cross-File Consistency Agent", data["summary"]]
                    lines.extend(f"- Internal: {item['source_file']} → {item['target_file']} ({', '.join(item['references'])})" for item in data["internal_dependencies"])
                    lines.extend(f"- External: {item['source_file']} → {item['dependency']} ({item['category']})" for item in data["external_dependencies"])
                    lines.extend(f"- **Unresolved:** {item['message']}" for item in data["inconsistencies"])
                    content = "\n".join(lines)
                elif agent_id == "data-profiling":
                    dataset_document = next((document for document in documents if document.structured_metadata), None)
                    if dataset_document is None:
                        raise ValueError("The parsed dataset is unavailable.")
                    data = {
                        "summary": _profile_summary(dataset_document),
                        "profile": dataset_document.structured_metadata,
                        "findings": [], "assumptions": [], "citations": [dataset_document.filename],
                    }
                    content = _agent_markdown(agent_id, data, source_catalog)
                elif agent_id == "clarification":
                    answered = [question for question in answers if question.answer]
                    migration_notice = (documents[0].structured_metadata or {}).get("cross_file_notice") if task.activity_id == "code-migration" and documents else None
                    data = {
                        "summary": (
                            f"Applied {len(answered)} clarification answer(s) captured before approval."
                            if answered
                            else "No unresolved clarification questions remained at approval."
                        ),
                        "findings": ([migration_notice] if migration_notice else []) + ([item["message"] for item in cross_file_check["inconsistencies"]] if task.activity_id == "software-development" else []),
                        "assumptions": [],
                        "citations": [],
                    }
                    content = _agent_markdown(agent_id, data, source_catalog)
                elif agent_id == "citation-sourcing":
                    cited = sorted({ref for claim in db.scalars(select(Claim).where(Claim.task_id == task.id)) for ref in claim.source_refs if ref in allowed_source_ids})
                    data = {"summary": f"Resolved {len(cited)} real source reference(s) from the task source registry.", "findings": [], "assumptions": [], "citations": cited}
                    content = _agent_markdown(agent_id, data, source_catalog)
                elif agent_id == "verification":
                    claims = list(db.scalars(select(Claim).where(Claim.task_id == task.id)))
                    deterministic = {str(claim.id): review for claim in claims if (review := _deterministic_claim_review(claim, source_catalog)) is not None}
                    reviews: list[dict] = list(deterministic.values())
                    sourced_claims = [claim for claim in claims if str(claim.id) not in deterministic]
                    batch_summaries: list[str] = []
                    for batch_number, offset in enumerate(range(0, len(sourced_claims), 5), start=1):
                        batch = sourced_claims[offset:offset + 5]
                        verification_prompt = f"""Verify these claims only against the supplied SOURCE excerpts in the task context.
Claims: {json.dumps([{'claim_id': str(claim.id), 'text': claim.text, 'source_refs': claim.source_refs} for claim in batch], ensure_ascii=False)}

{prompt}

Return only JSON: {{"summary":"...","reviews":[{{"claim_id":"exact id","status":"verified|contradicted|unsupported","confidence":0.0,"reason":"brief evidence-based reason"}}],"findings":[],"assumptions":[],"citations":[]}}
A claim is verified only when its cited SOURCE excerpt directly supports it. Source existence alone is insufficient."""
                        try:
                            batch_result = await ollama.generate_json(
                                verification_prompt,
                                system="You are OrchestAI's evidence verification gate. Return only valid JSON.",
                                max_tokens=800,
                                response_schema=GATE_RESPONSE_SCHEMA,
                            )
                            batch_summaries.append(str(batch_result.get("summary") or "Verification batch completed."))
                            reviews.extend(item for item in batch_result.get("reviews", []) if isinstance(item, dict))
                        except (httpx.HTTPError, ValueError, KeyError) as error:
                            _event(db, run.id, "verification_batch_failed", batch=batch_number, error=type(error).__name__)
                            reviews.extend({
                                "claim_id": str(claim.id), "status": "unsupported", "confidence": 0,
                                "reason": "Verification could not produce a valid structured review for this claim.",
                            } for claim in batch)
                    review_by_id = {str(item.get("claim_id")): item for item in reviews}
                    review_findings: list[str] = []
                    for claim in claims:
                        review = review_by_id.get(str(claim.id), {})
                        status_value = str(review.get("status", "unsupported"))
                        claim.status = status_value if status_value in {"verified", "contradicted", "unsupported"} else "unsupported"
                        try:
                            claim.confidence = min(max(float(review.get("confidence", 0)), 0), 1)
                        except (TypeError, ValueError):
                            claim.confidence = 0
                        claim.confidence = min(claim.confidence, _authority_confidence_cap(claim.source_refs, source_catalog))
                        claim.verification_reason = str(review.get("reason") or "Source content did not directly match the claim.")[:2000]
                        _event(db, run.id, "claim_verification_decision", claim_id=str(claim.id), status=claim.status,
                               confidence=claim.confidence, reason=claim.verification_reason, source_refs=claim.source_refs)
                        review_findings.append(f"{claim.status.upper()}: {claim.text} — {review.get('reason', 'No supporting evidence was identified.')}"[:1000])
                    data = {
                        "summary": " ".join(batch_summaries[:3]) or "Verification completed with safe fallbacks.",
                        "findings": review_findings[:8], "assumptions": [], "citations": [],
                    }
                    content = _agent_markdown(agent_id, data, source_catalog)
                elif agent_id == "prioritization-decision":
                    claims = list(db.scalars(select(Claim).where(Claim.task_id == task.id)))
                    deterministic = {str(claim.id): review for claim in claims if (review := _deterministic_claim_review(claim, source_catalog)) is not None}
                    decision_claims = [claim for claim in claims if str(claim.id) not in deterministic]
                    decision_prompt = f"""Assess the strategic options and risks using the registered evidence.
Claims: {json.dumps([{'claim_id': str(claim.id), 'text': claim.text, 'source_refs': claim.source_refs} for claim in decision_claims], ensure_ascii=False)}

{prompt}

Return only JSON: {{"summary":"chosen direction and rationale","reviews":[{{"claim_id":"exact id","status":"verified|unsupported","confidence":0.0,"reason":"brief evidence/decision rationale"}}],"findings":["ranked decision finding"],"assumptions":[],"citations":[]}}
Mark a factual claim verified only when its cited SOURCE excerpt supports it. Unsupported assumptions may inform scenarios but must not be presented as established facts."""
                    try:
                        raw_decision = await ollama.generate_json(
                            decision_prompt,
                            system="You are OrchestAI's evidence-aware strategic decision gate. Return only valid JSON.",
                            max_tokens=700,
                            response_schema=GATE_RESPONSE_SCHEMA,
                        )
                    except (httpx.HTTPError, ValueError, KeyError) as error:
                        _event(db, run.id, "decision_gate_failed", error=type(error).__name__)
                        raw_decision = {
                            "summary": "The decision gate could not produce a valid structured assessment; unresolved claims remain unsupported.",
                            "reviews": [{
                                "claim_id": str(claim.id), "status": "unsupported", "confidence": 0,
                                "reason": "Decision gate output was unavailable.",
                            } for claim in decision_claims],
                            "findings": ["Review the evidence-backed options before committing to a final direction."],
                            "assumptions": [], "citations": [],
                        }
                    review_by_id = {**{str(item.get("claim_id")): item for item in raw_decision.get("reviews", []) if isinstance(item, dict)}, **deterministic}
                    for claim in claims:
                        review = review_by_id.get(str(claim.id), {})
                        status_value = str(review.get("status", "unsupported"))
                        claim.status = status_value if status_value in {"verified", "unsupported"} else "unsupported"
                        try:
                            claim.confidence = min(max(float(review.get("confidence", 0)), 0), 1)
                        except (TypeError, ValueError):
                            claim.confidence = 0
                        claim.confidence = min(claim.confidence, _authority_confidence_cap(claim.source_refs, source_catalog))
                        claim.verification_reason = str(review.get("reason") or "Source content did not directly match the claim.")[:2000]
                        _event(db, run.id, "claim_verification_decision", claim_id=str(claim.id), status=claim.status,
                               confidence=claim.confidence, reason=claim.verification_reason, source_refs=claim.source_refs)
                    data = _normalise_agent_data(raw_decision, allowed_source_ids)
                    content = _agent_markdown(agent_id, data, source_catalog)
                if is_final and task.activity_id == "data-analysis":
                    content, data = _analysis_report(task, prior_outputs)
                elif is_final and task.activity_id == "code-migration":
                    migration_document = documents[0]
                    report_prompt = f"""Write a concise executive summary for this single-file migration report. Do not claim execution or testing.
Original request: {task.prompt}
Migration outputs: {json.dumps([item.get('data', {}) for item in prior_outputs[-3:]], ensure_ascii=False)[:12000]}
Return only JSON with a summary field."""
                    report_data = await ollama.generate_json(
                        report_prompt, system="You summarize an advisory code migration without claiming it was tested. Return only valid JSON.",
                        model=selected_model, max_tokens=300, response_schema=MIGRATION_REPORT_SUMMARY_SCHEMA,
                    )
                    data = {"summary": str(report_data.get("summary") or "Single-file migration advisory completed.")[:1200]}
                    content = _migration_report_markdown(task, data["summary"], prior_outputs, migration_document)
                elif is_final and task.activity_id == "software-development":
                    data = _software_report_data(task, prior_outputs)
                    content = _software_report_markdown(data)
                elif is_final:
                    claims = list(db.scalars(select(Claim).where(Claim.task_id == task.id)))
                    prompt += f"""

This is the final step. Ignore the earlier generic JSON shape and return only JSON matching this exact activity-specific contract:
{_final_contract(task.activity_id)}
Verified claim registry:
{json.dumps([{'text': claim.text, 'status': claim.status, 'confidence': claim.confidence, 'verification_reason': claim.verification_reason, 'source_refs': claim.source_refs} for claim in claims], ensure_ascii=False)}
Use verified claims normally. Omit contradicted claims. Explicitly qualify unsupported claims. Use concise complete values. Do not invent missing details. Use TBD or open_questions. sources may contain only exact SOURCE identifiers."""
                    if task.activity_id in {"research-report", "planning-strategy"}:
                        prompt += f"""
Visualization requirement: {json.dumps(visual_requirement)}
Resolve every visual request independently. Use datasets for numeric line/bar comparisons and timelines for named dated events. Every point/event must carry the exact verified SOURCE id. Timeline labels must be the real product/model name, never a numeric placeholder. Never interpolate or invent values. Leave unsupported visuals empty; the application will add a visible per-chart omission explanation."""
                    data = await ollama.generate_json(
                        prompt,
                        system=f"You are the final {AGENTS[agent_id].name} in OrchestAI. Return only valid JSON.",
                        model=selected_model,
                        max_tokens=1100,
                        response_schema=_final_response_schema(task.activity_id),
                    )
                    verified_source_ids = {ref for claim in claims if claim.status == "verified" for ref in claim.source_refs}
                    verified_sources = {source_id: source for source_id, source in source_catalog.items() if source_id in verified_source_ids}
                    if task.activity_id in {"research-report", "planning-strategy"}:
                        data["datasets"] = _normalise_datasets(data.get("datasets"), set(verified_sources))
                        data["timelines"] = _normalise_timelines(data.get("timelines"), set(verified_sources), verified_sources)
                        data["visual_notes"] = _resolve_visual_outputs(visual_requirement, data)
                    content = _final_markdown(task.activity_id, data, verified_sources)
                elif agent_id == "coding":
                    coding_prompt = prompt + f"""

Cross-file consistency check: {json.dumps(cross_file_check, ensure_ascii=False)}
Return the actual complete runnable proposed source files, not prose descriptions. Produce one to three internally consistent files using exactly this JSON structure:
{{"summary":"human-readable explanation","files":[{{"filename":"example.py","code":"complete source code","language":"python","dependencies":["dependency"]}}],"findings":["implementation note"]}}
Every code field is mandatory. Preserve uploaded filenames where appropriate, ensure internal imports and called symbols match across files, and do not use placeholders, ellipses, TODO-only bodies, or Markdown fences inside JSON strings."""
                    raw_data = await ollama.generate_json(
                        coding_prompt, system="You are OrchestAI's multi-file Coding Agent. Produce complete, mutually consistent proposed files as valid JSON.",
                        model=selected_model, max_tokens=4800, response_schema=MULTI_FILE_CODING_SCHEMA,
                    )
                    data = _normalise_multifile_coding_data(raw_data)
                    content = "\n".join(["### Coding Agent", data["summary"], "", *[f"#### `{item['filename']}`\n```{item['language']}\n{item['code']}\n```" for item in data["files"]]])
                elif agent_id == "migration-analysis":
                    local_imports = (documents[0].structured_metadata or {}).get("local_imports", [])
                    analysis_prompt = prompt + f"""

Analyze semantic migration risks before translating any code. Cover operators/functions with different behavior, type-system differences, library/API changes, and constructs requiring structural rewrites. Deterministically detected local imports: {json.dumps(local_imports)}. Return every local/project dependency you identify from the source in local_dependencies; exclude standard-library and public third-party packages. If any are present, state assumptions about their unmigrated interfaces. Return only the required migration-analysis JSON."""
                    raw_data = await ollama.generate_json(
                        analysis_prompt, system="You are OrchestAI's Migration Analysis Agent. Identify specific source-to-target behavioral risks. Return only valid JSON.",
                        model=selected_model, max_tokens=1400, response_schema=MIGRATION_ANALYSIS_SCHEMA,
                    )
                    data = _normalise_migration_analysis(raw_data)
                    data["local_dependencies"] = merge_local_dependencies(local_imports, data["local_dependencies"])
                    metadata = {**(documents[0].structured_metadata or {}), "local_imports": data["local_dependencies"], "cross_file_notice": cross_file_notice(data["local_dependencies"])}
                    documents[0].structured_metadata = metadata
                    content = "\n".join(["### Migration Analysis Agent", data["summary"], "", *[f"- **{item['construct']}**: {item['risk']} Migration approach: {item['migration_approach']}" for item in data["risk_points"]]])
                elif agent_id == "code-migration":
                    analysis_data = next((item["data"] for item in prior_outputs if item["agent_id"] == "migration-analysis"), {})
                    local_imports = merge_local_dependencies((documents[0].structured_metadata or {}).get("local_imports", []), analysis_data.get("local_dependencies", []))
                    migration_prompt = prompt + f"""

Produce the complete translated single file, informed by every Migration Analysis risk. Local project imports: {json.dumps(local_imports)}. Preserve references to those existing unmigrated files; never invent or rewrite their contents. Return JSON with exactly filename, full code, target language, dependencies, summary, and findings. The code must have no placeholders, ellipses, or Markdown fences."""
                    raw_data = await ollama.generate_json(
                        migration_prompt, system="You are OrchestAI's Code Migration Agent. Return complete translated source code as valid JSON.",
                        model=selected_model, max_tokens=3200, response_schema=CODING_RESPONSE_SCHEMA,
                    )
                    data = _normalise_coding_data(raw_data)
                    content = _specialist_markdown("coding", data).replace("### Coding Agent", "### Code Migration Agent", 1)
                elif agent_id == "behavior-comparison":
                    analysis_data = next((item["data"] for item in prior_outputs if item["agent_id"] == "migration-analysis"), {})
                    migration_data = next((item["data"] for item in prior_outputs if item["agent_id"] == "code-migration"), {})
                    local_imports = merge_local_dependencies((documents[0].structured_metadata or {}).get("local_imports", []), analysis_data.get("local_dependencies", []))
                    comparison_prompt = f"""Original source file:\n{documents[0].extracted_text[:16000]}
Migrated file:\n{migration_data.get('code', '')[:20000]}
Migration risk points:\n{json.dumps(analysis_data.get('risk_points', []), ensure_ascii=False)}
Local imports:\n{json.dumps(local_imports)}

Create an itemized manual verification checklist. Address every risk point with the specific migrated construct/line, possible behavioral difference, and exact manual verification. Include an integration item for unmigrated local imports when present. Do not claim execution or testing. Return only valid JSON."""
                    raw_data = await ollama.generate_json(
                        comparison_prompt, system="You are OrchestAI's Behavior Comparison Agent. Be specific and safety-critical. Return only valid JSON.",
                        model=selected_model, max_tokens=1800, response_schema=BEHAVIOR_COMPARISON_SCHEMA,
                    )
                    data = _normalise_behavior_comparison(raw_data, len(analysis_data.get("risk_points", [])))
                    if local_imports:
                        data["verification_points"] = [
                            item for item in data["verification_points"]
                            if not ("local import" in f"{item['construct']} {item['possible_difference']}".lower() and "none" in f"{item['construct']} {item['possible_difference']}".lower())
                        ]
                        dependency_names = ", ".join(local_imports)
                        if not any(any(name.lower() in f"{item['construct']} {item['possible_difference']}".lower() for name in local_imports) for item in data["verification_points"]):
                            data["verification_points"].append({
                                "construct": f"Local project dependencies: {dependency_names}",
                                "possible_difference": "These dependencies were not migrated and their target-language interfaces or side effects may differ.",
                                "manual_verification": "Migrate or adapt the referenced project files, then run integration tests against their real interfaces.",
                            })
                    content = "\n".join(["### Behavior Comparison Agent", data["summary"], "", *[f"- **{item['construct']}**: {item['possible_difference']} Manually verify: {item['manual_verification']}" for item in data["verification_points"]]])
                elif agent_id == "computation":
                    dataset_document = next((document for document in documents if document.structured_metadata and document.raw_content), None)
                    if dataset_document is None:
                        raise ValueError("The original dataset bytes are unavailable for sandbox execution.")
                    computation_prompt = f"""User analysis request:\n{task.prompt}
Clarification answers:\n{' '.join(f'{q.question}: {q.answer}' for q in answers if q.answer) or 'None'}
Dataset filename inside the sandbox: /workspace/input/{dataset_document.filename}
Dataset profile: {json.dumps(dataset_document.structured_metadata, ensure_ascii=False)}
Visualization requirement: {json.dumps(visual_requirement)}

Write complete Python/pandas code. It must read the exact sandbox input path above, print all computed metrics to stdout with clear labels, and save every requested chart as PNG under /workspace/output/. Never hardcode or estimate a result. Use matplotlib, pandas, numpy, or openpyxl only. Return JSON with summary, code, language='python', and dependencies."""
                    raw_data = await ollama.generate_json(
                        computation_prompt, system="You write auditable data-analysis code. You do not calculate results yourself. Return only valid JSON.",
                        model=selected_model, max_tokens=2600, response_schema=COMPUTATION_RESPONSE_SCHEMA,
                    )
                    code = str(raw_data.get("code") or "").strip()
                    if not code:
                        raise ValueError("Computation Agent did not return executable code.")
                    sandbox_result = await asyncio.to_thread(
                        run_sandboxed, code, "python", {dataset_document.filename: dataset_document.raw_content}, 30, 512,
                    )
                    attempts = 1
                    if sandbox_result.exit_code != 0 or sandbox_result.timed_out or sandbox_result.error:
                        repair_prompt = f"""Fix this data-analysis code after its sandbox failure. Return the same JSON contract with complete corrected code.
Original request: {task.prompt}
Dataset path: /workspace/input/{dataset_document.filename}
Dataset profile: {json.dumps(dataset_document.structured_metadata, ensure_ascii=False)}
Failed code: {code}
stderr/error: {sandbox_result.stderr or sandbox_result.error}
Do not invent results; only repair the code."""
                        repaired = await ollama.generate_json(
                            repair_prompt, system="You repair Python data-analysis code from real execution errors. Return only valid JSON.",
                            model=selected_model, max_tokens=2600, response_schema=COMPUTATION_RESPONSE_SCHEMA,
                        )
                        code = str(repaired.get("code") or "").strip()
                        sandbox_result = await asyncio.to_thread(
                            run_sandboxed, code, "python", {dataset_document.filename: dataset_document.raw_content}, 30, 512,
                        )
                        attempts = 2
                    execution_data = _sandbox_payload(sandbox_result)
                    data = {
                        "summary": str(raw_data.get("summary") or "Sandboxed computation prepared."),
                        "code": code, "language": "python", "dependencies": raw_data.get("dependencies", []),
                        "execution": execution_data, "attempts": attempts,
                    }
                    content = "\n".join([
                        "### Computation Agent", data["summary"], "", f"**Sandbox attempts:** {attempts}",
                        f"**Exit code:** {execution_data['exit_code']}", "", "```text",
                        execution_data["stdout"] or execution_data.get("stderr") or execution_data.get("error") or "No output was produced.", "```",
                    ])
                    _event(db, run.id, "sandbox_execution_completed", exit_code=sandbox_result.exit_code, attempts=attempts, timed_out=sandbox_result.timed_out, output_files=list(sandbox_result.output_files))
                elif agent_id == "insight-generation":
                    computation = next((item["data"] for item in prior_outputs if item["agent_id"] == "computation"), {})
                    execution_data = computation.get("execution", {})
                    if execution_data.get("exit_code") != 0 or execution_data.get("error") or execution_data.get("timed_out"):
                        data = {"summary": "No numerical interpretation was generated because sandbox computation did not succeed.", "findings": [], "assumptions": [], "citations": []}
                    else:
                        insight_prompt = f"""Original question: {task.prompt}
Real sandbox stdout (the only permitted source of numbers):
{execution_data.get('stdout', '')}

Explain what these results mean. Do not introduce, calculate, estimate, transform, round, or restate any number unless that exact numeric text appears in stdout. Return the standard compact JSON fields summary, findings, assumptions, citations (citations must be empty)."""
                        raw_data = await ollama.generate_json(
                            insight_prompt, system="You interpret executed results without adding any new numeric claims. Return only valid JSON.",
                            model=selected_model, max_tokens=700, response_schema=AGENT_RESPONSE_SCHEMA,
                        )
                        data = _normalise_agent_data(raw_data, set())
                    content = _agent_markdown(agent_id, data, source_catalog)
                elif agent_id == "dependency-assumptions":
                    coding_data = next((item["data"] for item in prior_outputs if item["agent_id"] == "coding"), {})
                    dependency_prompt = f"""Original request: {task.prompt}
Generated files: {json.dumps(coding_data.get('files', []), ensure_ascii=False)[:40000]}
Cross-file check: {json.dumps(cross_file_check, ensure_ascii=False)}

List every external dependency, internal cross-file dependency, and unresolved inconsistency separately. Include source_file and target_file where relevant. Do not claim verification. Each verification_status must be exactly 'not verified by execution'. Return only valid JSON."""
                    raw_data = await ollama.generate_json(
                        dependency_prompt, system="You audit dependency assumptions in proposed code without executing it. Return only valid JSON.",
                        model=selected_model, max_tokens=1000, response_schema=DEPENDENCY_ASSUMPTIONS_SCHEMA,
                    )
                    data = _normalise_dependency_assumptions(raw_data)
                    existing_dependencies = {item["name"].casefold() for item in data["dependencies"]}
                    declared = [dependency for file in coding_data.get("files", []) for dependency in file.get("dependencies", [])]
                    for dependency in declared:
                        if str(dependency).casefold() not in existing_dependencies:
                            data["dependencies"].append({
                                "name": str(dependency)[:300],
                                "category": "external", "source_file": "", "target_file": "",
                                "assumed_behavior": "The generated code assumes this dependency's installed API and runtime behavior match the calls made in the proposed implementation.",
                                "verification_status": "not verified by execution",
                            })
                    for dependency in cross_file_check.get("internal_dependencies", []):
                        data["dependencies"].append({"name": ", ".join(dependency.get("references", [])) or dependency["target_file"], "category": "internal cross-file", "source_file": dependency["source_file"], "target_file": dependency["target_file"], "assumed_behavior": "The referenced symbols and module interface remain compatible across the proposed files.", "verification_status": "not verified by execution"})
                    for inconsistency in cross_file_check.get("inconsistencies", []):
                        data["dependencies"].append({"name": inconsistency.get("reference", "unresolved reference"), "category": "unresolved inconsistency", "source_file": inconsistency.get("source_file", ""), "target_file": inconsistency.get("target_file", ""), "assumed_behavior": inconsistency["message"], "verification_status": "not verified by execution"})
                    content = "\n".join(["### Dependency Assumptions Agent", data["summary"], "", *[f"- **{item['name']}**: {item['assumed_behavior']} — not verified by execution" for item in data["dependencies"]]])
                elif agent_id == "edge-case-enumeration":
                    coding_data = next((item["data"] for item in prior_outputs if item["agent_id"] == "coding"), {})
                    edge_prompt = f"""Original requirements: {task.prompt}
Generated files: {json.dumps(coding_data.get('files', []), ensure_ascii=False)[:40000]}

Independently enumerate concrete single-file and cross-file edge cases the code should handle. Include the affected file and whether each case is cross-file. For each, explain why it matters and assess the code by inspection only as exactly one of: appears handled, appears unhandled, unclear from inspection. Do not claim execution. Return only valid JSON."""
                    raw_data = await ollama.generate_json(
                        edge_prompt, system="You enumerate edge cases independently from Testing and assess code only by inspection. Return only valid JSON.",
                        model=selected_model, max_tokens=1400, response_schema=EDGE_CASE_SCHEMA,
                    )
                    data = _normalise_edge_cases(raw_data)
                    content = "\n".join(["### Edge Case Enumeration Agent", data["summary"], "", *[f"- **{item['description']}** — {item['inspection_status']}: {item['why_it_matters']}" for item in data["edge_cases"]]])
                elif agent_id == "testing":
                    testing_prompt = prompt + """

Inspect the complete proposed code from Coding and the Edge Case Enumeration supplied in prior outputs. You cannot execute it. Return distinct proposed test cases without claiming any passed. Return JSON exactly as:
{"summary":"coverage summary","executed":false,"test_cases":[{"name":"test name","scenario":"specific input/setup","expected_result":"specific expected behavior"}]}
Preserve each meaningful edge case as its own test case and include integration tests for internal imports, symbol compatibility, shared data contracts, and cross-file call paths. executed must be false."""
                    raw_data = await ollama.generate_json(
                        testing_prompt, system="You are OrchestAI's Testing Agent. Propose tests, but never claim execution.",
                        model=selected_model, max_tokens=1200, response_schema=TESTING_RESPONSE_SCHEMA,
                    )
                    data = _normalise_testing_data(raw_data)
                    content = _specialist_markdown(agent_id, data)
                elif agent_id == "code-review":
                    review_prompt = prompt + """

Review the complete proposed code, enumerated edge cases, dependency assumptions, and proposed tests. Return every distinct issue as a checklist item. Return JSON exactly as:
{"summary":"review summary","findings":[{"specific_issue":"what and where in the code","category":"single-file or cross-file","file":"affected file(s)","why_it_matters":"what could go wrong","manual_verification_or_fix":"what to manually verify or fix"}]}
Review both each file independently and the project-wide consistency of imports, symbols, interfaces, naming, and shared data structures.
Do not claim the code was executed or verified."""
                    raw_data = await ollama.generate_json(
                        review_prompt, system="You are OrchestAI's Code Review Agent. Return a complete structured review.",
                        model=selected_model, max_tokens=1200, response_schema=CODE_REVIEW_RESPONSE_SCHEMA,
                    )
                    data = _normalise_review_data(raw_data)
                    content = _specialist_markdown(agent_id, data)
                elif agent_id == "documentation-generator":
                    coding_data = next((item["data"] for item in prior_outputs if item["agent_id"] == "coding"), {})
                    dependency_data = next((item["data"] for item in prior_outputs if item["agent_id"] == "dependency-assumptions"), {})
                    documentation_prompt = f"""Generated files: {json.dumps(coding_data.get('files', []), ensure_ascii=False)[:40000]}
Dependency assumptions: {json.dumps(dependency_data.get('dependencies', []), ensure_ascii=False)}

Document only behavior already visible in the code and assumptions. Return a module_summary plus one documentation entry per file, using that file's language convention and including purpose, parameters, return value, exceptions, and one short usage example. Do not add correctness claims. Return only valid JSON."""
                    raw_data = await ollama.generate_json(
                        documentation_prompt, system="You document proposed code without adding unverified behavior claims. Return only valid JSON.",
                        model=selected_model, max_tokens=1400, response_schema=DOCUMENTATION_SCHEMA,
                    )
                    data = _normalise_documentation(raw_data)
                    content = "\n".join(["### Documentation Generator Agent", data["summary"], "", data["module_summary"], "", *[f"#### `{item['filename']}`\n```{item['language']}\n{item['doc_block']}\n```\n**Usage example**\n```{item['language']}\n{item['usage_example']}\n```" for item in data["files"]]])
                elif agent_id == "design":
                    try:
                        raw_data = await ollama.generate_json(
                            prompt,
                            system="You are OrchestAI's Design Agent. Return a compact, complete JSON object only.",
                            model=selected_model,
                            max_tokens=1200,
                            response_schema=AGENT_RESPONSE_SCHEMA,
                        )
                        data = _normalise_agent_data(raw_data, allowed_source_ids)
                    except ValueError:
                        compact_prompt = f"""Create a concise software design for this request:
{task.prompt[:4000]}
Uploaded files: {json.dumps(cross_file_check.get('files', []))}
Internal references: {json.dumps(cross_file_check.get('internal_dependencies', []), ensure_ascii=False)[:5000]}
Unresolved references: {json.dumps(cross_file_check.get('inconsistencies', []), ensure_ascii=False)[:5000]}
Return only one compact JSON object with summary, findings (components, interfaces, files to change, trade-offs), assumptions, and citations arrays."""
                        try:
                            raw_data = await ollama.generate_json(
                                compact_prompt,
                                system="Return valid compact JSON only. Do not use Markdown.",
                                model=selected_model,
                                max_tokens=1000,
                                response_schema=AGENT_RESPONSE_SCHEMA,
                            )
                            data = _normalise_agent_data(raw_data, allowed_source_ids)
                            _event(db, run.id, "design_compact_retry_succeeded")
                        except ValueError:
                            files = cross_file_check.get("files", [])
                            internal = cross_file_check.get("internal_dependencies", [])
                            unresolved = cross_file_check.get("inconsistencies", [])
                            data = {
                                "summary": "A conservative design map was created from the uploaded source structure after the model could not return valid structured JSON.",
                                "findings": [
                                    f"Keep the uploaded source unit organized across: {', '.join(files)}." if files else "No source files were uploaded; implementation boundaries must be established during Coding.",
                                    *[f"Preserve the interface from {item['source_file']} to {item['target_file']}: {', '.join(item.get('references', []))}." for item in internal[:3]],
                                    *[f"Resolve before implementation: {item['message']}" for item in unresolved[:2]],
                                ][:5],
                                "assumptions": ["This fallback design is based on static source inspection and has not been executed."],
                                "citations": [],
                            }
                            _event(db, run.id, "design_static_fallback_used")
                    content = _agent_markdown(agent_id, data, source_catalog)
                elif agent_id not in {"cross-file-consistency", "data-profiling", "clarification", "citation-sourcing", "verification", "prioritization-decision", "computation", "insight-generation", "migration-analysis", "code-migration", "behavior-comparison", "dependency-assumptions", "edge-case-enumeration", "documentation-generator", "design"}:
                    try:
                        raw_data = await ollama.generate_json(
                            prompt,
                            system=f"You are the {AGENTS[agent_id].name} in OrchestAI. Return only valid JSON.",
                            model=selected_model,
                            max_tokens=850,
                            response_schema=AGENT_RESPONSE_SCHEMA,
                        )
                        data = _normalise_agent_data(raw_data, allowed_source_ids)
                    except ValueError:
                        data = {
                            "summary": f"{AGENTS[agent_id].name} could not return valid structured output; the workflow continued with an explicitly qualified empty contribution.",
                            "findings": ["No reliable structured findings were produced at this step."],
                            "assumptions": ["Downstream agents must not treat this step as evidence or a completed factual analysis."],
                            "citations": [],
                        }
                        _event(db, run.id, "agent_structured_fallback_used", agent_id=agent_id, position=position)
                    targeted_source_ids: list[str] = []
                    if task.activity_id == "planning-strategy" and agent_id in {"research", "analysis"} and retrieval.enabled:
                        claim_queries = list(dict.fromkeys(
                            query
                            for finding in data.get("findings", [])
                            for query in build_claim_search_queries(task.prompt, str(finding))
                        ))
                        targeted = await _search_distinct_queries(task.prompt, claim_queries, limit=15)
                        stored_targeted = _persist_retrieved_sources(db, task, targeted)
                        for source in stored_targeted:
                            source_id = str(source.id)
                            source_catalog[source_id] = {
                                "title": source.title, "url": source.url, "provider": source.provider,
                                "excerpt": source.excerpt,
                                "authority": source_authority(source.title, source.url or ""),
                            }
                            targeted_source_ids.append(source_id)
                        allowed_source_ids.update(targeted_source_ids)
                        _event(
                            db, run.id, "claim_retrieval_completed", agent_id=agent_id,
                            queries=claim_queries, sources=len(targeted_source_ids),
                        )
                    if agent_id in {"research", "analysis", "synthesis", "option-generation", "risk-constraint"}:
                        data["claim_ids"] = _record_claims(
                            db, task.id, agent_id, data, task.prompt, source_catalog, targeted_source_ids,
                        )
                        _event(
                            db,
                            run.id,
                            "provenance_updated",
                            agent_id=agent_id,
                            claim_ids=data["claim_ids"],
                            source_refs=data["citations"],
                        )
                    content = _agent_markdown(agent_id, data, source_catalog)
                output = {"agent_id": agent_id, "content": content, "data": data, "model": selected_model}
                prior_outputs.append(output)
                step_run.output = output
                step_run.status = "completed"
                step_run.completed_at = _now()
                _event(db, run.id, "step_completed", agent_id=agent_id, position=position)
                db.commit()

            final_content = prior_outputs[-1]["content"] if prior_outputs else "No output was produced."
            result = db.scalar(select(TaskResult).where(TaskResult.task_id == task.id))
            structured = {
                "model": settings.general_model,
                "steps": prior_outputs,
                "sources": [{"id": source_id, **source} for source_id, source in source_catalog.items()],
                "claims": [{"id": str(claim.id), "text": claim.text, "status": claim.status, "confidence": claim.confidence, "verification_reason": claim.verification_reason, "source_refs": claim.source_refs} for claim in db.scalars(select(Claim).where(Claim.task_id == task.id))],
                "datasets": prior_outputs[-1].get("data", {}).get("datasets", []) if prior_outputs else [],
                "timelines": prior_outputs[-1].get("data", {}).get("timelines", []) if prior_outputs else [],
                "visual_requirement": visual_requirement,
                "visual_notes": prior_outputs[-1].get("data", {}).get("visual_notes", []) if prior_outputs else [],
            }
            if task.activity_id == "data-analysis" and prior_outputs:
                structured.update(prior_outputs[-1].get("data", {}))
            if result is None:
                db.add(TaskResult(task_id=task.id, content=final_content, structured_output=structured))
            else:
                result.content = final_content
                result.structured_output = structured
            task.status = "completed"
            run.status = "completed"
            run.completed_at = _now()
            _event(db, run.id, "run_completed", result_available=True)
            db.commit()
        except (httpx.HTTPError, ValueError, KeyError) as error:
            db.rollback()
            task = db.get(Task, task_id)
            run = db.get(TaskRun, run_id)
            if task and run:
                failed_step = db.scalar(
                    select(AgentStepRun)
                    .where(AgentStepRun.run_id == run.id, AgentStepRun.status == "running")
                    .order_by(AgentStepRun.position.desc())
                )
                failure_message = _failure_message(error)[:2000]
                if failed_step:
                    failed_step.status = "failed"
                    failed_step.error = failure_message
                    failed_step.completed_at = _now()
                task.status = "failed"
                run.status = "failed"
                run.error = failure_message
                run.completed_at = _now()
                _event(db, run.id, "run_failed", error=run.error)
                db.commit()
