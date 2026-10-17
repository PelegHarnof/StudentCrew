from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import uuid

from . import __version__
from .errors import CrewError
from .storage import digest, harness_fingerprint, private_dir, RunStore, utc_now


def git(repo, *args, binary=False):
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, timeout=30)
    if result.returncode:
        raise CrewError(result.stderr.decode(errors="replace").strip() or "Git command failed")
    return result.stdout if binary else result.stdout.decode().strip()


def repo_root(path):
    root = Path(git(Path(path).resolve(), "rev-parse", "--show-toplevel")).resolve()
    if root != Path(path).resolve():
        raise CrewError(f"Use the repository root: {root}")
    return root


def validate_task(task):
    if not isinstance(task, dict) or not isinstance(task.get("prompt"), str) or not task["prompt"].strip():
        raise CrewError("Task requires a non-empty prompt")
    checks = task.get("checks", [])
    if not isinstance(checks, list):
        raise CrewError("checks must be a list")
    names = set()
    for check in checks:
        if not isinstance(check, dict) or not isinstance(check.get("name"), str) or not check["name"]:
            raise CrewError("Every check requires a name")
        if check["name"] in names:
            raise CrewError("Check names must be unique")
        names.add(check["name"])
        argv = check.get("argv")
        if not isinstance(argv, list) or not argv or not all(isinstance(item, str) and "\0" not in item for item in argv):
            raise CrewError("Checks use argument arrays, never shell command strings")
        timeout = check.get("timeout_s", 300)
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0 < timeout <= 21600:
            raise CrewError("Invalid check timeout")
    return task


def ensure_local_exclusion(repo):
    exclude = Path(git(repo, "rev-parse", "--git-path", "info/exclude"))
    if not exclude.is_absolute():
        exclude = repo / exclude
    if exclude.is_symlink():
        raise CrewError("Refusing to rewrite a symlinked Git exclusion file")
    exclude.parent.mkdir(parents=True, exist_ok=True)
    existing = exclude.read_text() if exclude.exists() else ""
    if "/.crew/" not in existing.splitlines():
        with exclude.open("a") as stream:
            stream.write(("\n" if existing and not existing.endswith("\n") else "") + "/.crew/\n")


def prepare(repo, task, *, mode="crew", base="HEAD"):
    validate_task(task)
    if mode not in ("crew", "codex"):
        raise CrewError("mode must be crew or codex")
    repo = repo_root(repo)
    baseline = git(repo, "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}")
    ensure_local_exclusion(repo)
    local = private_dir(repo / ".crew")
    run_id = "run-" + uuid.uuid4().hex[:16]
    run_path = private_dir(local / "runs") / run_id
    worktree = private_dir(local / "worktrees") / run_id
    dirty = git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all", binary=True).decode(errors="replace")
    git(repo, "worktree", "add", "--detach", str(worktree), baseline)
    manifest = {
        "schema_version": 1, "crew_version": __version__, "run_id": run_id, "mode": mode,
        "harness_fingerprint": harness_fingerprint(), "initial_snapshot_hash": snapshot(worktree)["hash"],
        "created_at": utc_now(), "repository": str(repo), "base_commit": baseline,
        "worktree": str(worktree), "original_dirty_status": dirty,
        "task": task, "spec_hash": digest(task), "status": "PREPARED",
        "bindings": {}, "dispatches": [], "usage": [], "verification": None,
        "review": None, "decision": None, "started_at": None, "finished_at": None,
        "elapsed_s": None, "started_monotonic_ns": None, "timing_valid": False,
    }
    try:
        return RunStore.create(run_path, manifest)
    except BaseException:
        git(repo, "worktree", "remove", str(worktree))
        raise


def snapshot(worktree):
    """Hash tracked and non-ignored new files, including index and committed edits."""
    worktree = Path(worktree).resolve()
    names = git(worktree, "ls-files", "-z", "--cached", "--others", "--exclude-standard", binary=True)
    entries = []
    for raw in sorted(set(name for name in names.split(b"\0") if name)):
        name = os.fsdecode(raw)
        path = worktree / name
        if not path.parent.resolve().is_relative_to(worktree):
            raise CrewError(f"Source path escapes through a parent symlink: {name}")
        try:
            metadata = path.lstat()
        except FileNotFoundError:
            entries.append({"path": name, "kind": "deleted"})
            continue
        if stat.S_ISLNK(metadata.st_mode):
            content = os.fsencode(os.readlink(path))
            kind = "symlink"
        elif stat.S_ISREG(metadata.st_mode):
            content = path.read_bytes()
            kind = "file"
        else:
            raise CrewError(f"Unsupported source object: {name}")
        entries.append({"path": name, "kind": kind, "mode": metadata.st_mode & 0o777,
                        "sha256": hashlib.sha256(content).hexdigest()})
    return {"hash": digest(entries), "entries": entries}


def capture_candidate(store, label):
    run = store.load()
    state = snapshot(run["worktree"])
    patch = git(run["worktree"], "diff", "--binary", run["base_commit"], "--", binary=True)
    untracked = git(run["worktree"], "ls-files", "--others", "--exclude-standard", "-z", binary=True)
    new_files = {}
    for raw in untracked.split(b"\0"):
        if raw:
            name = os.fsdecode(raw)
            path = Path(run["worktree"]) / name
            if path.is_symlink():
                new_files[name] = {"symlink": os.readlink(path)}
            else:
                new_files[name] = {"hex": path.read_bytes().hex()}
    artifact = store.artifact(label + ".candidate.json", json.dumps({
        "snapshot": state, "tracked_patch_hex": patch.hex(), "untracked_files": new_files,
        "git_head": git(run["worktree"], "rev-parse", "HEAD"),
    }, ensure_ascii=True))
    return {"snapshot_hash": state["hash"], "file_count": len(state["entries"]), "artifact": artifact}
