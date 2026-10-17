from __future__ import annotations

import json
import math
from pathlib import Path
import re

from .errors import CrewError
from .repository import snapshot
from .storage import file_digest, utc_now
from .telemetry import usage_summary


PUBLIC_EVENTS = {
    "run.prepared", "agent.bound", "dispatch.submitting", "dispatch.finished", "check.finished",
    "verification.started", "verification.finished", "run.accepted", "usage.imported",
    "operator.annotation", "dispatch.recovered",
    "agent.starting", "agent.started", "agent.start_failed", "pane.created",
}
PUBLIC_STATES = {"pending", "ambiguous", "failed", "settled", "blocked", "source_changed"}


def public_timeline(events):
    output = []
    for event in events:
        if event["event"] not in PUBLIC_EVENTS:
            continue
        row = {"seq": event["seq"], "at": event["at"], "event": event["event"]}
        source = event["data"]
        data = {}
        for key in ("elapsed_s", "index", "checks", "exit_code"):
            value = source.get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                data[key] = value
        for key in ("passed", "source_unchanged", "timed_out", "cancelled", "orphaned_children"):
            if isinstance(source.get(key), bool):
                data[key] = source[key]
        if source.get("role") in ("coordinator", "builder", "scout", "reviewer"):
            data["role"] = source["role"]
        if source.get("status") in PUBLIC_STATES:
            data["status"] = source["status"]
        if source.get("kind") in ("human_approval", "clarification", "manual_repair", "environment_change"):
            data["kind"] = source["kind"]
        row["data"] = data
        output.append(row)
    return output


def summary(store):
    events = store.events()
    run = store.load()
    checked = run["verification"]
    current_hash = snapshot(run["worktree"])["hash"]
    current_verified = bool(checked and checked["passed"] and checked["snapshot_hash"] == current_hash)
    from .storage import digest
    spec_intact = digest(run["task"]) == run["spec_hash"] and bool(events) and events[0]["data"].get("spec_hash") == run["spec_hash"]
    models = sorted({row["actual_model"] for row in run["usage"]
                     if re.fullmatch(r"(?:gpt-|claude-|gemini-)[a-z0-9.-]+", row["actual_model"])})
    return {
        "schema_version": 1, "run_id": run["run_id"], "mode": run["mode"],
        "crew_version": run["crew_version"], "spec_hash": run["spec_hash"],
        "harness_fingerprint": run["harness_fingerprint"], "spec_integrity_valid": spec_intact,
        "base_commit": run["base_commit"], "candidate_hash": current_hash,
        "status": "STALE" if run["status"] == "READY" and (not current_verified or not spec_intact) else run["status"],
        "current_source_verified": current_verified,
        "started_at": run["started_at"], "finished_at": run["finished_at"],
        "elapsed_s": run["elapsed_s"], "dispatch_count": len(run["dispatches"]),
        "timing_valid": run.get("timing_valid", False),
        "coordinator_timing_covered": bool(run["dispatches"] and run["dispatches"][0]["role"] == "coordinator"),
        "repair_dispatches": max(0, sum(row["role"] == "builder" for row in run["dispatches"]) - 1),
        "check_count": len(checked["checks"]) if checked else 0,
        "usage": usage_summary(run), "reported_models": models,
        "event_count": len(events), "private_event_chain_tip": events[-1]["hash"] if events else None,
        "operator_annotations_recorded": sum(row["event"] == "operator.annotation" for row in events),
        "human_intervention_coverage": "manual_annotations_require_audit",
        "execution_trace_coverage": "all_harness_operations_and_check_logs; native_agent_internals_require_provider_traces",
        "timing_scope": "first recorded dispatch through acceptance; preparation excluded; see protocol for missing coordinator work",
        "transport": "herdr-native-agent-cli",
    }


def export_public(store, destination):
    # Allowlist projection: no prompt, terminal text, argv, filenames, paths, or decision prose.
    with store.lock():
        metrics = summary(store)
        timeline = public_timeline(store.events())
        allowed_statuses = {"PREPARED", "WORKING", "NEEDS_INSPECTION", "BLOCKED", "SOURCE_CHANGED_DURING_READ_ONLY_ROLE",
                            "AWAITING_VERIFICATION", "VERIFIED_REVIEW_REQUIRED", "NOT_VERIFIED", "AWAITING_ARBITRATION", "READY", "STALE"}
        if metrics["status"] not in allowed_statuses or metrics["mode"] not in ("crew", "codex"):
            raise CrewError("Public export rejected unexpected free-text status/mode")
        if not re.fullmatch(r"run-[a-f0-9]{16}", metrics["run_id"]):
            raise CrewError("Public export rejected malformed run identifier")
        for key in ("spec_hash", "candidate_hash", "harness_fingerprint"):
            if not re.fullmatch(r"[a-f0-9]{64}", metrics[key]):
                raise CrewError("Public export rejected malformed evidence digest")
        destination = Path(destination).resolve()
        if destination.exists():
            raise CrewError("Choose a new export directory; existing evidence is never overwritten")
        destination.mkdir(parents=True)
        (destination / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
        (destination / "timeline.jsonl").write_text("".join(json.dumps(row) + "\n" for row in timeline))
        text = (
            "# StudentCrew run evidence\n\n"
            f"Mode: {metrics['mode']}\n\nStatus: {metrics['status']}\n\n"
            f"Current candidate verified: {metrics['current_source_verified']}\n\n"
            f"Recorded elapsed seconds: {metrics['elapsed_s']}\n\n"
            f"Usage coverage: {metrics['usage']['coverage']}\n\n"
            "This bundle contains allowlisted metrics and execution milestones. Raw prompts, code, "
            "terminal output, account information, and local paths remain private. Missing usage is "
            "unknown, not zero. This single run does not establish a performance claim.\n\n"
            "The local hash chain detects accidental/tampered records against its current tip; it is "
            "not an independent timestamp or proof that its owner could not rewrite the whole chain.\n"
        )
        (destination / "README.md").write_text(text)
        files = {path.name: file_digest(path) for path in destination.iterdir() if path.is_file()}
        (destination / "manifest.json").write_text(json.dumps({
            "exported_at": utc_now(), "files": files,
            "private_event_chain_tip": metrics["private_event_chain_tip"],
        }, indent=2) + "\n")
        return metrics
