from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import platform
import shlex
import sys
import time
import uuid

from .errors import CrewError, TransportError
from .herdr import Herdr, identity, same_occupant, validate_agent
from .process import run_command
from .repository import capture_candidate, snapshot
from .storage import digest, utc_now


def checked_run(store):
    run = store.load()
    events = store.events()
    if digest(run["task"]) != run["spec_hash"] or not events or events[0]["data"].get("spec_hash") != run["spec_hash"]:
        raise CrewError("Frozen task or acceptance checks changed; prepare a new run")
    return run


def bind(store, *, role, target, transport=None):
    transport = transport or Herdr()
    with store.lock():
        run = checked_run(store)
        if role not in ("coordinator", "builder", "scout", "reviewer"):
            raise CrewError("Unknown role")
        if run["mode"] == "codex" and role != "coordinator":
            raise CrewError("Codex-only runs cannot bind crew workers")
        agent = transport.get(target)
        validate_agent(agent, role, run["worktree"])
        run["bindings"][role] = {"target": agent["pane_id"], "identity": identity(agent),
                                  "bound_at": utc_now()}
        store.save(run)
        store.append("agent.bound", {"role": role, "pane_id": agent["pane_id"], "identity": identity(agent)})
        return run["bindings"][role]


def render_prompt(run, role, instruction):
    contract = {
        "coordinator": "Own acceptance criteria and arbitration. Read source directly. When delegation is permitted, use Herdr only. Preserve existing project instructions.",
        "builder": "Implement only this task. Preserve project instructions. Do not start or prompt other agents. Report changed files, checks, and unresolved issues.",
        "scout": "Investigate without editing source or executing unapproved commands. Return file paths, relevant contracts, uncertainties, and URLs for any web research. Do not start other agents.",
        "reviewer": "Review without changing source. Inspect the full candidate, not just unstaged git diff. Return evidence-backed defects with file, trigger, impact, and validation. Do not start other agents.",
    }[role]
    orchestration = ""
    if role == "coordinator":
        executable = Path(__file__).resolve().parents[2] / "bin" / "crew"
        harness_command = shlex.join([sys.executable, str(executable)] if executable.is_file()
                                     else [sys.executable, "-m", "student_crew"])
        run_path = Path(run["repository"]) / ".crew" / "runs" / run["run_id"]
        orchestration = (
            f"\nHarness: {harness_command}\nRun directory: {run_path}\nMode: {run['mode']}\n"
            "Use its --help for argument syntax. Keep operational notes in the run directory, not source files. "
            "Write a final decision.json there with verdict, reason, and snapshot_hash, but leave finish to the caller after this turn settles. "
            "Never use native agent lifecycle state as a test result.\n"
        )
        if run["mode"] == "crew":
            orchestration += (
                "For implementation dispatch the pre-bound builder using crew dispatch; do not compete with its source edits. "
                "Run crew verify directly; then dispatch the pre-bound reviewer against the verified candidate. "
                "Read its evidence, resolve genuine findings with the builder, and reverify/review changed code. "
                "Worker instruction files may be written in the run directory. Use bounded --timeout-ms suitable for the task.\n"
            )
        else:
            orchestration += "Implement and inspect the feature yourself. Do not delegate to other agents. Run crew verify using the frozen checks.\n"
    return (f"StudentCrew run {run['run_id']} · role {role}\n{contract}\n"
            "Herdr communication: if its native skill is not already in context, read it once with `herdr --skill`. "
            "Before any Herdr control, require inherited HERDR_ENV=1 and a nonempty HERDR_PANE_ID; "
            "stop if missing and never set them yourself. Codex coordinates message delivery; "
            "workers return results in this conversation and must not start, prompt, or control peer agents. "
            "The skill does not expand your role or tool permissions.\n"
            f"Working copy: {run['worktree']}\nBase commit: {run['base_commit']}\n"
            f"Task:\n{run['task']['prompt']}\n\nInstruction:\n{instruction}\n"
            "Agent completion is not proof that verification passed. Never bypass permissions." + orchestration)


def dispatch(store, *, role, instruction, timeout_ms=30000, transport=None):
    transport = transport or Herdr()
    transport.require_context()
    with store.lock():
        run = checked_run(store)
        if run["finished_at"]:
            raise CrewError("Run is already finalized")
        if role not in run["bindings"]:
            raise CrewError("Bind a worker in this run's isolated working copy first")
        if any(row["status"] in ("ambiguous", "blocked") or (row["status"] == "pending" and
               (row["role"] != "coordinator" or role == "coordinator")) for row in run["dispatches"]):
            raise CrewError("A prior submission is unresolved. Inspect it; do not blindly resend")
        limit = {"builder": 3, "reviewer": 3, "scout": 2, "coordinator": 10}[role]
        if sum(row["role"] == role for row in run["dispatches"]) >= limit:
            raise CrewError(f"The {role} invocation limit was reached; preserve evidence and reassess the task")
        binding = run["bindings"][role]
        agent = transport.get(binding["target"])
        validate_agent(agent, role, run["worktree"], ready=True)
        if not same_occupant(binding["identity"], agent):
            raise CrewError("The bound pane's agent identity changed; bind the intended agent again")
        binding["identity"] = identity(agent)
        dispatch_id = "call-" + uuid.uuid4().hex[:12]
        candidate = capture_candidate(store, dispatch_id)
        if role == "reviewer" and (not run["verification"] or not run["verification"]["passed"]
                                   or run["verification"]["snapshot_hash"] != candidate["snapshot_hash"]):
            raise CrewError("Verify the current candidate before asking for its final review")
        request = render_prompt(run, role, instruction)
        request_artifact = store.artifact(dispatch_id + ".prompt.txt", request)
        record = {"id": dispatch_id, "role": role, "status": "pending", "started_at": utc_now(),
                  "snapshot_before": candidate["snapshot_hash"], "request": request_artifact,
                  "elapsed_s": None, "response": None}
        run["dispatches"].append(record)
        run["started_at"] = run["started_at"] or record["started_at"]
        run["started_monotonic_ns"] = run.get("started_monotonic_ns") or time.monotonic_ns()
        run["status"] = "WORKING"
        if role in ("builder", "coordinator"):
            run["verification"] = run["review"] = run["decision"] = None
        store.save(run)
        store.append("dispatch.submitting", {"dispatch_id": dispatch_id, "role": role,
                                               "prompt_sha256": request_artifact["sha256"]})
    # Never hold the run lock while waiting: a coordinator must be able to invoke
    # crew commands for its child workers. Finalization reloads their newer state.
    started = time.monotonic()
    updates = {}
    error_to_raise = None
    try:
        result = transport.prompt(binding["target"], request, timeout_ms=timeout_ms)
        settled = result.get("agent", {})
        if not same_occupant(binding["identity"], settled):
            raise TransportError("Agent identity changed while awaiting completion", ambiguous=True)
        state = settled.get("agent_status")
        if state not in ("idle", "done", "blocked"):
            raise TransportError("Agent has not reached a recognized settled state", ambiguous=True)
        updates["status"] = "blocked" if state == "blocked" else "settled"
        read = transport.read(binding["target"])
        updates["response"] = store.artifact(dispatch_id + ".response.json", json.dumps(read))
        updates["response_truncated"] = bool(read.get("truncated", False))
        updates["snapshot_after"] = snapshot(run["worktree"])["hash"]
        if role in ("reviewer", "scout") and updates["snapshot_after"] != record["snapshot_before"]:
            updates["status"] = "source_changed"
    except BaseException as error:
        updates["status"] = "failed" if isinstance(error, TransportError) and not error.ambiguous else "ambiguous"
        updates["error_code"] = error.code if isinstance(error, TransportError) else type(error).__name__
        error_to_raise = error
    finally:
        with store.lock():
            run = store.load()
            record = next(item for item in run["dispatches"] if item["id"] == dispatch_id)
            record.update(updates)
            if updates.get("status") in ("settled", "blocked", "source_changed"):
                run["bindings"][role]["identity"] = identity(settled)
            record["finished_at"] = utc_now()
            record["elapsed_s"] = round(time.monotonic() - started, 6)
            if record["status"] in ("ambiguous", "failed"):
                run["status"] = "NEEDS_INSPECTION"
            elif record["status"] == "blocked":
                run["status"] = "BLOCKED"
            elif record["status"] == "source_changed":
                run["status"] = "SOURCE_CHANGED_DURING_READ_ONLY_ROLE"
                run["verification"] = run["review"] = None
            elif role == "reviewer":
                run["review"] = {"dispatch_id": dispatch_id, "snapshot_hash": record["snapshot_after"],
                                 "response_truncated": record["response_truncated"]}
                run["status"] = "AWAITING_ARBITRATION"
            elif role != "coordinator" or not run["verification"]:
                run["status"] = "AWAITING_VERIFICATION"
            store.save(run)
            store.append("dispatch.finished", {"dispatch_id": dispatch_id, "role": role,
                                               "status": record["status"], "elapsed_s": record["elapsed_s"]})
    if error_to_raise is not None:
        raise error_to_raise
    return record


def verify(store):
    with store.lock():
        run = checked_run(store)
        if run["finished_at"]:
            raise CrewError("Run is already finalized")
        if any(row["status"] in ("ambiguous", "blocked") or (row["status"] == "pending" and row["role"] != "coordinator")
               for row in run["dispatches"]):
            raise CrewError("Resolve active or ambiguous agent work before running verification")
        attempt = "check-" + uuid.uuid4().hex[:12]
        before = capture_candidate(store, attempt)
        run["verification"] = run["review"] = run["decision"] = None
        store.save(run)
        store.append("verification.started", {"attempt": attempt, "snapshot_hash": before["snapshot_hash"]})
        results = []
        for index, check in enumerate(run["task"].get("checks", [])):
            try:
                result = run_command(check["argv"], cwd=run["worktree"],
                                     log_dir=store.path / "checks" / attempt / str(index),
                                     timeout_s=check.get("timeout_s", 300)).as_dict()
            except CrewError as error:
                result = {"exit_code": None, "timed_out": False, "cancelled": False, "orphaned_children": False,
                          "elapsed_s": 0, "error": str(error)}
            result["name"] = check["name"]
            results.append(result)
            store.append("check.finished", {"attempt": attempt, "index": index,
                                            "exit_code": result["exit_code"], "elapsed_s": result["elapsed_s"],
                                            "timed_out": result["timed_out"], "cancelled": result["cancelled"],
                                            "orphaned_children": result["orphaned_children"]})
            if result["cancelled"]:
                break
        after = snapshot(run["worktree"])["hash"]
        passed = bool(results) and len(results) == len(run["task"]["checks"]) and all(
            row["exit_code"] == 0 and not row["timed_out"] and not row["cancelled"] and not row["orphaned_children"] for row in results)
        passed = passed and before["snapshot_hash"] == after
        verification = {"passed": passed, "snapshot_hash": after, "source_unchanged": before["snapshot_hash"] == after,
                        "checks": results, "attempt": attempt, "finished_at": utc_now()}
        run["verification"] = verification
        run["status"] = "VERIFIED_REVIEW_REQUIRED" if passed else "NOT_VERIFIED"
        store.save(run)
        store.append("verification.finished", {"passed": passed, "checks": len(results), "snapshot_hash": after,
                                               "source_unchanged": verification["source_unchanged"]})
        return verification


def recover(store, *, dispatch_id, evidence_file, transport=None):
    """Record explicit inspection after uncertainty; never replay the prompt."""
    transport = transport or Herdr()
    transport.require_context()
    evidence = Path(evidence_file).read_text()
    if not evidence.strip():
        raise CrewError("Recovery requires a written inspection note")
    with store.lock():
        run = checked_run(store)
        record = next((row for row in run["dispatches"] if row["id"] == dispatch_id), None)
        if not record or record["status"] not in ("pending", "ambiguous", "blocked"):
            raise CrewError("This dispatch does not require recovery")
        binding = run["bindings"][record["role"]]
        agent = transport.get(binding["target"])
        validate_agent(agent, record["role"], run["worktree"], ready=True)
        if not same_occupant(binding["identity"], agent):
            raise CrewError("Agent changed; inspect the original execution separately before recovery")
        binding["identity"] = identity(agent)
        stamp = uuid.uuid4().hex[:12]
        note = store.artifact("recovery-" + stamp + ".txt", evidence)
        observed = store.artifact("recovery-" + stamp + ".terminal.json", json.dumps(transport.read(binding["target"])))
        record["status"] = "recovered_by_inspection"
        record["recovery"] = {"note": note, "observed": observed, "at": utc_now()}
        run["verification"] = run["review"] = run["decision"] = None
        run["status"] = "AWAITING_VERIFICATION"
        store.save(run)
        store.append("dispatch.recovered", {"dispatch_id": dispatch_id, "role": record["role"],
                                            "note_sha256": note["sha256"]})
        return record


def annotate(store, *, kind, note_file):
    if kind not in ("human_approval", "clarification", "manual_repair", "environment_change"):
        raise CrewError("Unsupported annotation kind")
    note = Path(note_file).read_text()
    if not note.strip():
        raise CrewError("Annotation note cannot be empty")
    with store.lock():
        artifact = store.artifact("note-" + uuid.uuid4().hex[:12] + ".txt", note)
        return store.append("operator.annotation", {"kind": kind, "note": artifact})


def finish(store, *, decision):
    if not isinstance(decision, dict) or decision.get("verdict") != "accept" or not isinstance(decision.get("reason"), str) or not decision["reason"].strip():
        raise CrewError("A recorded coordinator decision must accept the change with a reason")
    with store.lock():
        run = checked_run(store)
        if run["finished_at"]:
            raise CrewError("Run is already finalized")
        if any(row["status"] in ("pending", "ambiguous", "blocked") for row in run["dispatches"]):
            raise CrewError("Settle or explicitly recover all agent work before final acceptance")
        state = snapshot(run["worktree"])["hash"]
        checked = run["verification"]
        if not checked or not checked["passed"] or checked["snapshot_hash"] != state:
            raise CrewError("The current source has not passed verification")
        if decision.get("snapshot_hash") != state:
            raise CrewError("Decision does not identify this verified source snapshot")
        if run["mode"] == "crew" and (not run["review"] or run["review"]["snapshot_hash"] != state
                                        or run["review"]["response_truncated"]):
            raise CrewError("Complete the current candidate's independent review before acceptance")
        if not run["started_at"]:
            raise CrewError("No measured agent execution was recorded; a fixture is not a completed benchmark")
        run["decision"] = decision
        run["finished_at"] = utc_now()
        wall_elapsed = (datetime.fromisoformat(run["finished_at"]) - datetime.fromisoformat(run["started_at"])).total_seconds()
        mono_start = run.get("started_monotonic_ns")
        monotonic_elapsed = (time.monotonic_ns() - mono_start) / 1e9 if mono_start else None
        run["timing_valid"] = bool(monotonic_elapsed is not None and monotonic_elapsed >= 0 and abs(monotonic_elapsed - wall_elapsed) < 2)
        run["elapsed_s"] = round(monotonic_elapsed, 6) if run["timing_valid"] else None
        run["wall_elapsed_s"] = wall_elapsed
        run["status"] = "READY"
        run["environment"] = {"system": platform.system(), "release": platform.release(),
                              "machine": platform.machine(), "python": platform.python_version()}
        store.save(run)
        store.append("run.accepted", {"snapshot_hash": state, "elapsed_s": run["elapsed_s"],
                                      "decision_hash": digest(decision)})
        return run
