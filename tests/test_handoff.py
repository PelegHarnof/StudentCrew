import json

import pytest

from student_crew.errors import CrewError, HerdrContextError
from student_crew.handoff import resume_in_herdr
from student_crew.herdr import Herdr


SESSION = "00000000-0000-4000-8000-000000000001"


def test_handoff_outside_herdr_never_launches_codex(tmp_path, monkeypatch):
    monkeypatch.delenv("HERDR_ENV", raising=False)
    monkeypatch.delenv("HERDR_PANE_ID", raising=False)
    monkeypatch.setattr("os.execvp", lambda *args: pytest.fail("Must not launch outside Herdr"))
    with pytest.raises(HerdrContextError):
        resume_in_herdr(SESSION, project_root=tmp_path)
    assert not (tmp_path / "private").exists()


@pytest.fixture
def managed_terminal(monkeypatch):
    # Synthetic inherited context; never contacts a Herdr session or a provider.
    monkeypatch.setenv("HERDR_ENV", "1")
    monkeypatch.setenv("HERDR_PANE_ID", "w-fixture:p-fixture")
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("sys.stdout.isatty", lambda: True)


def test_handoff_resumes_existing_session_and_records_attempt(tmp_path, managed_terminal, monkeypatch):
    config = tmp_path / "private" / "development" / "herdr-resume.json"
    config.parent.mkdir(parents=True)
    config.write_text(json.dumps({"session_id": SESSION}))
    calls = []
    monkeypatch.setattr("os.execvp", lambda *args: calls.append(args))
    resume_in_herdr(project_root=tmp_path)
    command, argv = calls[0]
    assert command == "codex"
    assert argv[:4] == ["codex", "resume", SESSION, "--no-daemon"]
    assert argv[4:6] == ["-C", str(tmp_path)]
    assert not any("bypass" in part or "trust-all" in part for part in argv)
    record_path, = (config.parent / "handoffs").glob("*.json")
    record = json.loads(record_path.read_text())
    assert record["status"] == "launch_requested"
    assert record["live_readiness"] == "not_yet_verified"
    assert record_path.stat().st_mode & 0o777 == 0o600


def test_handoff_rejects_a_nonterminal(tmp_path, managed_terminal, monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    with pytest.raises(CrewError, match="terminal shell"):
        resume_in_herdr(SESSION, project_root=tmp_path)


def test_handoff_retains_launch_failure(tmp_path, managed_terminal, monkeypatch):
    def missing(*args):
        raise FileNotFoundError("synthetic missing Codex")
    monkeypatch.setattr("os.execvp", missing)
    with pytest.raises(FileNotFoundError):
        resume_in_herdr(SESSION, project_root=tmp_path)
    path, = (tmp_path / "private" / "development" / "handoffs").glob("*.json")
    assert json.loads(path.read_text())["status"] == "launch_failed"


def test_new_coordinators_avoid_the_shared_background_server():
    from subprocess import CompletedProcess
    calls = []
    def runner(argv, **kwargs):
        calls.append(argv)
        return CompletedProcess(argv, 0, '{"result":{"agent":{}}}', '')
    transport = Herdr(env={"HERDR_ENV": "1", "HERDR_PANE_ID": "w-fixture:p-fixture"}, runner=runner)
    transport.start("coordinator", "w-fixture:p-new", "fixture-coord")
    assert calls[0][-2:] == ["--", "--no-daemon"]
