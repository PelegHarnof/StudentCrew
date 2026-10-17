import json
from pathlib import Path
import sys

import pytest

from student_crew.errors import CrewError
from student_crew.repository import capture_candidate, git, prepare, snapshot, validate_task
from student_crew.workflow import finish, verify


def test_dirty_original_is_preserved_and_worktree_starts_at_commit(repo, task):
    (repo / "app.py").write_text("unsaved user work\n")
    (repo / "personal.txt").write_text("untracked user work\n")
    before = git(repo, "status", "--porcelain=v1", "-z", binary=True)
    store = prepare(repo, task)
    assert (repo / "app.py").read_text() == "unsaved user work\n"
    assert (repo / "personal.txt").read_text() == "untracked user work\n"
    assert git(repo, "status", "--porcelain=v1", "-z", binary=True) == before
    assert (Path(store.load()["worktree"]) / "app.py").read_text() == "value = 1\n"


def test_capture_contains_staged_untracked_and_committed_changes(run):
    worktree = Path(run.load()["worktree"])
    (worktree / "app.py").write_text("value = 2\n")
    git(worktree, "add", "app.py")
    (worktree / "new.py").write_text("new = True\n")
    captured = capture_candidate(run, "first")
    artifact = json.loads(Path(captured["artifact"]["file"]).read_text())
    assert "new.py" in artifact["untracked_files"]
    assert b"value = 2" in bytes.fromhex(artifact["tracked_patch_hex"])
    git(worktree, "commit", "-m", "synthetic candidate")
    again = capture_candidate(run, "second")
    assert b"value = 2" in bytes.fromhex(json.loads(Path(again["artifact"]["file"]).read_text())["tracked_patch_hex"])


def test_failed_checks_remain_failure(run):
    result = verify(run)
    assert result["passed"] is False
    assert result["checks"][0]["exit_code"] != 0
    assert run.load()["status"] == "NOT_VERIFIED"


def test_missing_checks_never_pass(repo):
    store = prepare(repo, {"prompt": "fixture", "checks": []})
    assert verify(store)["passed"] is False


def test_verification_rejects_source_mutation_even_when_command_exits_zero(repo):
    store = prepare(repo, {"prompt": "fixture", "checks": [{
        "name": "mutator", "argv": [sys.executable, "-c", "open('app.py','w').write('value = 999')"]
    }]})
    result = verify(store)
    assert result["checks"][0]["exit_code"] == 0
    assert not result["source_unchanged"]
    assert not result["passed"]


def test_stale_verification_cannot_be_accepted(repo, task):
    store = prepare(repo, task, mode="codex")
    worktree = Path(store.load()["worktree"])
    (worktree / "app.py").write_text("value = 2\n")
    check = verify(store)
    assert check["passed"]
    (worktree / "app.py").write_text("value = 3\n")
    with pytest.raises(CrewError, match="not passed"):
        finish(store, decision={"verdict": "accept", "reason": "fixture", "snapshot_hash": check["snapshot_hash"]})


def test_missing_executable_is_recorded_as_failed_check(repo):
    store = prepare(repo, {"prompt": "fixture", "checks": [{"name": "missing", "argv": ["crew-nonexistent-binary-fixture"]}]})
    result = verify(store)
    assert not result["passed"]
    assert result["checks"][0]["exit_code"] is None
    assert "Could not start" in result["checks"][0]["error"]


@pytest.mark.parametrize("checks", [[{"name": "bad", "argv": "echo hi"}], [{"name": "bad", "argv": []}], [{"name": "bad", "argv": ["x"], "timeout_s": 0}]])
def test_checks_are_explicit_argument_arrays_with_deadlines(checks):
    with pytest.raises(CrewError):
        validate_task({"prompt": "fixture", "checks": checks})


def test_deleted_file_changes_snapshot(run):
    worktree = Path(run.load()["worktree"])
    before = snapshot(worktree)["hash"]
    (worktree / "app.py").unlink()
    state = snapshot(worktree)
    assert state["hash"] != before
    assert {"path": "app.py", "kind": "deleted"} in state["entries"]


def test_verification_does_not_read_stale_python_bytecode(run):
    import os
    import subprocess
    worktree = Path(run.load()["worktree"])
    source = worktree / "app.py"
    source.write_text("value = 2\n")
    metadata = source.stat()
    environment = os.environ.copy()
    environment.pop("PYTHONPYCACHEPREFIX", None)
    environment.pop("PYTHONDONTWRITEBYTECODE", None)
    subprocess.run([sys.executable, "-c", "assert __import__('app').value == 2"], cwd=worktree,
                   env=environment, check=True)
    assert list((worktree / "__pycache__").glob("*.pyc"))
    source.write_text("value = 1\n")
    os.utime(source, ns=(metadata.st_atime_ns, metadata.st_mtime_ns))
    # Same size/mtime as the cached passing module: a plain import can see old 2.
    result = verify(run)
    assert not result["passed"]
    assert result["checks"][0]["exit_code"] != 0
