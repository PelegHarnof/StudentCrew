import json
from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired

import pytest

from student_crew.errors import CrewError, HerdrContextError, TransportError
from student_crew.herdr import Herdr
from student_crew.repository import snapshot
from student_crew.workflow import bind, dispatch, finish, recover, verify


def test_outside_herdr_cannot_contact_any_session():
    calls = []
    herdr = Herdr(env={}, runner=lambda *a, **k: calls.append(a))
    with pytest.raises(HerdrContextError):
        herdr.get("w1:p1")
    assert calls == []


def test_context_requires_pane_identity_not_only_an_environment_flag():
    with pytest.raises(HerdrContextError):
        Herdr(env={"HERDR_ENV": "1"}).require_context()


def test_native_prompt_is_atomic_bounded_and_uses_agent_surface():
    commands = []
    def runner(argv, **kwargs):
        commands.append((argv, kwargs))
        return CompletedProcess(argv, 0, json.dumps({"result": {"type": "agent_prompted", "agent": {}}}), "")
    transport = Herdr(env={"HERDR_ENV": "1", "HERDR_PANE_ID": "w1:p1"}, runner=runner)
    transport.prompt("worker", "quotes ' and shell $(literal)", timeout_ms=1234)
    argv = commands[0][0]
    assert argv[:4] == ["herdr", "agent", "prompt", "worker"]
    assert argv[4] == "quotes ' and shell $(literal)"
    assert argv[5:] == ["--wait", "--timeout", "1234"]
    assert commands[0][1]["timeout"] == 6.234


def test_split_preserves_focus_and_explicit_working_directory():
    commands = []
    def runner(argv, **kwargs):
        commands.append(argv)
        return CompletedProcess(argv, 0, '{"result":{"pane":{"pane_id":"w1:p2"}}}', '')
    transport = Herdr(env={"HERDR_ENV": "1", "HERDR_PANE_ID": "w1:p1"}, runner=runner)
    transport.split(direction="down", cwd="/synthetic/project")
    assert commands[0][-1] == "--no-focus"
    assert "--current" in commands[0]
    assert "/synthetic/project" in commands[0]


def test_unsupported_model_is_not_substituted():
    with pytest.raises(TransportError, match="pinned"):
        Herdr().start("scout", "w1:p2", "scout", model="gemini-argon")


def test_already_working_agent_is_not_prompted(run, fake):
    target = fake.add("builder", status="working")
    bind(run, role="builder", target=target, transport=fake)
    with pytest.raises(TransportError, match="not ready"):
        dispatch(run, role="builder", instruction="fixture", transport=fake)
    assert fake.prompts == []


def test_successful_builder_response_does_not_make_tests_pass(run, fake):
    target = fake.add("builder")
    bind(run, role="builder", target=target, transport=fake)
    result = dispatch(run, role="builder", instruction="fixture", transport=fake)
    assert result["status"] == "settled"
    assert run.load()["verification"] is None
    assert verify(run)["passed"] is False


def test_ambiguous_timeout_cannot_be_resent_blindly(run, fake):
    target = fake.add("builder")
    bind(run, role="builder", target=target, transport=fake)
    def timeout(*args):
        raise TransportError("timeout", code="timeout", ambiguous=True)
    fake.behavior = timeout
    with pytest.raises(TransportError):
        dispatch(run, role="builder", instruction="fixture", transport=fake)
    assert run.load()["dispatches"][0]["status"] == "ambiguous"
    with pytest.raises(CrewError, match="unresolved"):
        dispatch(run, role="builder", instruction="fixture", transport=fake)
    assert len(fake.prompts) == 1


def test_agent_replacement_during_wait_is_not_accepted(run, fake):
    target = fake.add("builder")
    bind(run, role="builder", target=target, transport=fake)
    fake.behavior = lambda *args: fake.agents[target].update(terminal_id="replacement")
    with pytest.raises(TransportError, match="identity changed"):
        dispatch(run, role="builder", instruction="fixture", transport=fake)


def test_review_source_mutation_invalidates_checks(run, fake):
    worktree = Path(run.load()["worktree"])
    (worktree / "app.py").write_text("value = 2\n")
    assert verify(run)["passed"]
    target = fake.add("reviewer")
    bind(run, role="reviewer", target=target, transport=fake)
    fake.behavior = lambda *args: (worktree / "app.py").write_text("value = 3\n")
    result = dispatch(run, role="reviewer", instruction="fixture", transport=fake)
    assert result["status"] == "source_changed"
    assert run.load()["verification"] is None


def test_complete_synthetic_crew_run_requires_review_and_arbitration(run, fake):
    target = fake.add("builder")
    bind(run, role="builder", target=target, transport=fake)
    fake.behavior = lambda *args: (Path(run.load()["worktree"]) / "app.py").write_text("value = 2\n")
    dispatch(run, role="builder", instruction="fixture", transport=fake)
    fake.behavior = None
    checked = verify(run)
    decision = {"verdict": "accept", "reason": "synthetic fixture only", "snapshot_hash": checked["snapshot_hash"]}
    with pytest.raises(CrewError, match="independent review"):
        finish(run, decision=decision)
    reviewer = fake.add("reviewer", "w-fixture:p-review")
    bind(run, role="reviewer", target=reviewer, transport=fake)
    dispatch(run, role="reviewer", instruction="Review fixture", transport=fake)
    assert finish(run, decision=decision)["status"] == "READY"


def test_coordinator_can_delegate_to_builder_while_herdr_waits(run, fake):
    coordinator = fake.add("coordinator", "w-fixture:p-coord")
    builder = fake.add("builder", "w-fixture:p-build")
    bind(run, role="coordinator", target=coordinator, transport=fake)
    bind(run, role="builder", target=builder, transport=fake)
    def delegate(target, text):
        if target == coordinator:
            dispatch(run, role="builder", instruction="nested fixture", transport=fake)
    fake.behavior = delegate
    dispatch(run, role="coordinator", instruction="Delegate fixture", transport=fake)
    assert len(run.load()["dispatches"]) == 2
    assert all(row["status"] == "settled" for row in run.load()["dispatches"])


def test_explicit_recovery_records_inspection_without_replaying_input(run, fake, tmp_path):
    target = fake.add("builder")
    bind(run, role="builder", target=target, transport=fake)
    def timeout(*args):
        raise TransportError("timeout", ambiguous=True)
    fake.behavior = timeout
    with pytest.raises(TransportError):
        dispatch(run, role="builder", instruction="fixture", transport=fake)
    evidence = tmp_path / "inspection.txt"
    evidence.write_text("Synthetic inspection: worker is settled; verify source anew before acceptance.")
    identifier = run.load()["dispatches"][0]["id"]
    recovered = recover(run, dispatch_id=identifier, evidence_file=evidence, transport=fake)
    assert recovered["status"] == "recovered_by_inspection"
    assert len(fake.prompts) == 1
    assert run.load()["verification"] is None


def test_frozen_acceptance_checks_cannot_be_silently_replaced(run):
    value = run.load()
    value["task"]["checks"] = []
    run.save(value)
    with pytest.raises(CrewError, match="Frozen task"):
        verify(run)


def test_first_turn_can_add_session_metadata_but_later_session_replacement_is_rejected(run, fake):
    target = fake.add("builder")
    fake.agents[target]["agent_session"] = None
    bind(run, role="builder", target=target, transport=fake)
    fake.behavior = lambda *args: fake.agents[target].update(agent_session={"kind": "id", "value": "first-session"})
    assert dispatch(run, role="builder", instruction="first fixture", transport=fake)["status"] == "settled"
    assert run.load()["bindings"]["builder"]["identity"]["agent_session"]["value"] == "first-session"
    fake.agents[target]["agent_session"] = {"kind": "id", "value": "replacement-session"}
    with pytest.raises(CrewError, match="identity changed"):
        dispatch(run, role="builder", instruction="second fixture", transport=fake)


def test_startup_response_and_arguments_are_preserved(run, fake, monkeypatch):
    from student_crew import cli
    target = fake.add("builder")
    fake.start = lambda *args, **kwargs: {"agent": fake.get(target), "argv": ["kiro-cli", "--model", "claude-opus-5.5"]}
    monkeypatch.setattr(cli, "Herdr", lambda: fake)
    assert cli.main(["start", "--run", str(run.path), "--role", "builder", "--pane", target, "--name", "fixture-builder"]) == 0
    event = next(row for row in run.events() if row["event"] == "agent.started")
    artifact = json.loads(Path(event["data"]["artifact"]["file"]).read_text())
    assert artifact["argv"][-1] == "claude-opus-5.5"


def test_codex_only_start_rejects_delegation_before_any_herdr_call(repo, task, monkeypatch):
    from student_crew import cli
    from student_crew.repository import prepare
    store = prepare(repo, task, mode="codex")
    monkeypatch.setattr(cli, "Herdr", lambda: pytest.fail("No Herdr call is permitted for this worker"))
    assert cli.main(["start", "--run", str(store.path), "--role", "builder", "--pane", "unused", "--name", "unused"]) == 2
