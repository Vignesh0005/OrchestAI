from __future__ import annotations

import hashlib
import json
import re

from sqlalchemy import select

from app.models import SoftwareFinding, Task, TaskRun


FINAL_STATUSES = {"fixed_by_regeneration", "still_open"}
KINDS = {"cross_file", "dependency"}


def _clean_files(values) -> list[str]:
    return sorted({str(value).strip()[:1000] for value in values if str(value).strip()})


def _identity(kind: str, files: list[str], description: str) -> str:
    # Identifier-like tokens make scaler.mean_/scaler_mean and PCA interface
    # findings stable even if an agent changes explanatory prose around them.
    identifiers = sorted(set(re.findall(r"[A-Za-z_][A-Za-z0-9_.]*", description.casefold())))
    meaningful = [token for token in identifiers if token not in {"the", "and", "does", "not", "match", "from", "with", "file", "code"}]
    # `kind` deliberately does not participate in identity. When both analyzers
    # report the same issue it remains one finding owned by the first detector,
    # rather than appearing once as cross_file and again as dependency.
    basis = json.dumps({"files": files, "identifiers": meaningful[:16], "description": description.casefold() if not meaningful else ""}, sort_keys=True)
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


def upsert_findings(db, task: Task, run: TaskRun, kind: str, entries: list[dict]) -> list[SoftwareFinding]:
    if kind not in KINDS:
        raise ValueError(f"Unsupported software finding kind: {kind}")
    stored = []
    for entry in entries:
        description = str(entry.get("description") or "").strip()
        if not description:
            continue
        files = _clean_files(entry.get("files") or [])
        fingerprint = _identity(kind, files, description)
        finding = db.scalar(select(SoftwareFinding).where(SoftwareFinding.run_id == run.id, SoftwareFinding.fingerprint == fingerprint))
        if finding is None:
            finding = SoftwareFinding(
                task_id=task.id, run_id=run.id, fingerprint=fingerprint, kind=kind,
                severity=str(entry.get("severity") or "warning")[:16], files=files,
                description=description[:4000], status="detected",
            )
            db.add(finding)
            db.flush()
        else:
            finding.severity = str(entry.get("severity") or finding.severity)[:16]
            finding.files = files
            finding.description = description[:4000]
        stored.append(finding)
    return stored


def cross_file_entries(analysis: dict) -> list[dict]:
    return [{
        "severity": "error",
        "files": [item.get("source_file"), item.get("target_file")],
        "description": item.get("message") or item.get("reference") or "Unresolved cross-file reference.",
    } for item in analysis.get("inconsistencies", [])]


def dependency_entries(dependencies: list[dict]) -> list[dict]:
    entries = []
    for item in dependencies:
        name = str(item.get("name") or "").strip()
        assumption = str(item.get("assumed_behavior") or "").strip()
        description = assumption if item.get("category") == "unresolved inconsistency" else f"{name}: {assumption}".strip(": ")
        if not description:
            continue
        entries.append({
            "severity": "error" if item.get("category") == "unresolved inconsistency" else "info",
            "files": [item.get("source_file"), item.get("target_file")],
            "description": description,
        })
    return entries


def finalize_findings(db, run_id, final_cross_file_analysis: dict) -> list[SoftwareFinding]:
    findings = list(db.scalars(select(SoftwareFinding).where(SoftwareFinding.run_id == run_id).order_by(SoftwareFinding.created_at, SoftwareFinding.id)))
    current_cross = {
        _identity("cross_file", _clean_files(entry.get("files") or []), str(entry.get("description") or ""))
        for entry in cross_file_entries(final_cross_file_analysis)
    }
    for finding in findings:
        if finding.kind == "cross_file" or finding.severity in {"error", "warning"}:
            # Actionable dependency inconsistencies use the same deterministic
            # cross-file evidence as the consistency analyzer. Informational
            # external dependency assumptions remain open/qualified because
            # regeneration cannot prove a third-party runtime contract.
            finding.status = "still_open" if finding.fingerprint in current_cross else "fixed_by_regeneration"
        else:
            finding.status = "still_open"
    db.flush()
    return findings


def serialize_findings(findings: list[SoftwareFinding]) -> list[dict]:
    return [{
        "id": str(item.id), "kind": item.kind, "severity": item.severity,
        "files": item.files, "description": item.description, "status": item.status,
    } for item in findings]


def build_views(findings: list[dict]) -> dict[str, list[dict]]:
    views = {"cross_file": [], "dependency": []}
    for finding in findings:
        kind = str(finding.get("kind") or "")
        if kind not in views:
            raise ValueError(f"Unknown merged finding kind: {kind}")
        views[kind].append(finding)
    return views


def guard_views(findings: list[dict], views: dict[str, list[dict]]) -> None:
    expected = {str(item.get("id")): str(item.get("status")) for item in findings}
    if len(expected) != len(findings):
        raise ValueError("Merged findings contain duplicate IDs.")
    rendered: dict[str, str] = {}
    for kind, items in views.items():
        for item in items:
            finding_id = str(item.get("id"))
            if finding_id in rendered:
                raise ValueError(f"Finding {finding_id} appears more than once across report views.")
            if str(item.get("kind")) != kind:
                raise ValueError(f"Finding {finding_id} appears in the wrong report view.")
            rendered[finding_id] = str(item.get("status"))
    if rendered != expected:
        raise ValueError("Report views do not exactly match the merged finding registry and statuses.")
    if any(status not in FINAL_STATUSES for status in rendered.values()):
        raise ValueError("Every report finding must have a final lifecycle status.")


def guarded_views(findings: list[dict], candidate_views: dict[str, list[dict]] | None = None) -> tuple[dict[str, list[dict]], bool]:
    views = candidate_views if candidate_views is not None else build_views(findings)
    try:
        guard_views(findings, views)
        return views, False
    except ValueError:
        # The single automatic assembler revision is deterministic: discard the
        # contradictory section projections and rebuild them from the registry.
        revised = build_views(findings)
        guard_views(findings, revised)
        return revised, True
