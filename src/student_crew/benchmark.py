from __future__ import annotations

import os
from pathlib import Path
import platform
import uuid
from concurrent.futures import ThreadPoolExecutor

from .errors import CrewError
from .repository import git, prepare, repo_root, snapshot, validate_task
from .reporting import summary
from .storage import digest, harness_fingerprint, private_dir, RunStore, utc_now, write_json


def prepare_pair(repo, task, *, base="HEAD", codex_model):
    """Prepare matched arms only. Never launches the feature benchmark."""
    validate_task(task)
    if not task.get("checks"):
        raise CrewError("A benchmark requires predeclared acceptance checks")
    if not codex_model or not isinstance(codex_model, str):
        raise CrewError("Pin the same Codex coordinator/baseline model before a benchmark")
    repo = repo_root(repo)
    baseline = git(repo, "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}")
    identifier = "pair-" + uuid.uuid4().hex[:16]
    folder = private_dir(private_dir(repo / ".crew" / "benchmarks") / identifier)
    pair = {
        "schema_version": 1, "pair_id": identifier, "created_at": utc_now(),
        "state": "PREPARING", "base_commit": baseline, "spec_hash": digest(task),
        "harness_fingerprint": harness_fingerprint(),
        "codex_model": codex_model, "launch_mode": "parallel_shared_host",
        "feature_execution_started": False, "arms": {},
        "environment": {"system": platform.system(), "release": platform.release(),
                        "machine": platform.machine(), "logical_cpu_count": os.cpu_count()},
        "limitations": ["Concurrent arms share CPU, memory, disk, network, and possible provider account limits.",
                        "A feature race is a case study. Repeated counterbalanced solo trials are needed for broader claims.",
                        "Capture all coordinator and worker usage; unobservable usage remains unknown."],
    }
    write_json(folder / "pair.json", pair)
    try:
        for mode in ("crew", "codex"):
            store = prepare(repo, task, mode=mode, base=baseline)
            pair["arms"][mode] = str(store.path)
            run = store.load()
            run["benchmark_pair"] = identifier
            run["codex_model"] = codex_model
            store.save(run)
            write_json(folder / "pair.json", pair)
    except BaseException:
        pair["state"] = "PREPARATION_INCOMPLETE"
        write_json(folder / "pair.json", pair)
        raise
    pair["state"] = "PREPARED_NOT_STARTED"
    write_json(folder / "pair.json", pair)
    return folder, pair


def launch_pair(pair_file, *, instruction, timeout_ms=600000, transport_factory=None):
    """Explicit live operation, called only when the user's feature is supplied."""
    import json
    from .herdr import Herdr, validate_agent, same_occupant
    from .workflow import dispatch
    pair_file = Path(pair_file).resolve()
    pair = json.loads(pair_file.read_text())
    if pair["state"] != "PREPARED_NOT_STARTED" or pair["feature_execution_started"]:
        raise CrewError("This pair was already submitted; use a fresh pair for a repeat trial")
    if pair["harness_fingerprint"] != harness_fingerprint():
        raise CrewError("Harness changed after preparation; prepare a fresh benchmark pair")
    if set(pair["arms"]) != {"crew", "codex"}:
        raise CrewError("Both benchmark arms must be prepared")
    transports, stores = {}, {}
    for mode, path in pair["arms"].items():
        store = RunStore(path)
        run = store.load()
        if run["mode"] != mode or digest(run["task"]) != pair["spec_hash"] or run["base_commit"] != pair["base_commit"]:
            raise CrewError("Benchmark task/base differs from the frozen protocol")
        if run["dispatches"] or snapshot(run["worktree"])["hash"] != run["initial_snapshot_hash"]:
            raise CrewError("Benchmark arms must have no previous turns or source edits")
        transport = transport_factory(mode) if transport_factory else Herdr()
        transport.require_context()
        required = ("coordinator", "builder", "reviewer") if mode == "crew" else ("coordinator",)
        for role in required:
            binding = run["bindings"].get(role)
            if not binding:
                raise CrewError(f"Bind the {mode} arm's {role} before either arm starts")
            agent = transport.get(binding["target"])
            validate_agent(agent, role, run["worktree"], ready=True)
            if not same_occupant(binding["identity"], agent):
                raise CrewError("Bound benchmark agent was replaced")
        stores[mode], transports[mode] = store, transport
    pair["state"] = "RUNNING"
    pair["feature_execution_started"] = True
    pair["submitted_at"] = utc_now()
    pair["common_instruction_hash"] = digest(instruction)
    write_json(pair_file, pair)
    errors = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = {mode: pool.submit(dispatch, stores[mode], role="coordinator", instruction=instruction,
                                     timeout_ms=timeout_ms, transport=transports[mode]) for mode in stores}
        for mode, future in futures.items():
            try:
                future.result()
            except Exception as error:
                errors[mode] = {"kind": type(error).__name__, "message": str(error)}
    pair["state"] = "NEEDS_INSPECTION" if errors else "ARMS_SETTLED_AWAITING_DECISIONS"
    pair["errors"] = errors
    pair["settled_at"] = utc_now()
    write_json(pair_file, pair)
    return pair


def compare_pair(pair_file):
    import json
    from datetime import datetime
    pair = json.loads(Path(pair_file).read_text())
    arms = {name: summary(RunStore(path)) for name, path in pair["arms"].items()}
    if set(arms) != {"crew", "codex"}:
        raise CrewError("Both benchmark arms must exist")
    for name, arm in arms.items():
        if arm["mode"] != name or arm["spec_hash"] != pair["spec_hash"] or arm["base_commit"] != pair["base_commit"] or not arm["spec_integrity_valid"]:
            raise CrewError("Benchmark arms no longer match their frozen task/base")
    eligible = all(arm["status"] == "READY" and arm["current_source_verified"] and arm["elapsed_s"]
                   and arm["timing_valid"] and arm["coordinator_timing_covered"]
                   for arm in arms.values())
    return {
        "pair_id": pair["pair_id"], "arms": arms,
        "start_skew_s": abs((datetime.fromisoformat(arms["crew"]["started_at"]) - datetime.fromisoformat(arms["codex"]["started_at"])).total_seconds())
                        if all(arm["started_at"] for arm in arms.values()) else None,
        "quality_eligible_for_timing_comparison": bool(eligible),
        "codex_elapsed_divided_by_crew_elapsed": arms["codex"]["elapsed_s"] / arms["crew"]["elapsed_s"] if eligible else None,
        "token_comparison": "incomplete_until_every_invocation_in_both_arms_is_audited",
        "limitations": pair["limitations"],
        "publication_status": "local_draft_requires_methodology_and_privacy_review",
    }
