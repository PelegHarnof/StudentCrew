import json
from pathlib import Path
import sys

import pytest

from student_crew.benchmark import compare_pair, launch_pair, prepare_pair
from student_crew.errors import CrewError
from student_crew.process import run_command
from student_crew.reporting import export_public
from student_crew.storage import file_lock
from student_crew.telemetry import import_usage, parse_usage, usage_summary


def test_event_log_tampering_is_detected(run):
    path = run.path / "events.jsonl"
    path.write_text(path.read_text().replace('run.prepared', 'run.tampered'))
    with pytest.raises(CrewError, match="integrity"):
        run.events()


def test_run_operations_are_exclusive(run):
    with run.lock():
        with pytest.raises(CrewError, match="active operation"):
            with run.lock():
                pass


def test_codex_usage_keeps_cached_reasoning_subcategories_separate():
    text = '\n'.join(json.dumps({"type": "turn.completed", "usage": {
        "input_tokens": 100, "cached_input_tokens": 80, "output_tokens": 20,
        "reasoning_output_tokens": 15}}) for _ in range(2))
    usage, semantics = parse_usage("codex", text)
    assert usage["input_tokens"] == 200
    assert usage["cached_input_tokens"] == 160
    assert usage["reasoning_tokens"] == 30
    assert usage["total_tokens"] is None


def test_agy_cumulative_trace_uses_last_result_not_sum():
    rows = [{"event": "result", "usage": {"input_tokens": n, "output_tokens": n // 2, "thinking_tokens": 2}}
            for n in (100, 300)]
    usage, _ = parse_usage("agy", '\n'.join(json.dumps(row) for row in rows))
    assert usage["input_tokens"] == 300
    assert usage["output_tokens"] == 150


@pytest.mark.parametrize("value", [-1, True, "123", 1.2])
def test_invalid_usage_is_not_counted(value):
    with pytest.raises(CrewError):
        parse_usage("codex", json.dumps({"type": "turn.completed", "usage": {"input_tokens": value}}))


def test_kiro_tokens_stay_unknown_until_actual_schema_is_verified():
    with pytest.raises(CrewError, match="verified native usage schema"):
        parse_usage("kiro", '{}')


def test_unknown_usage_is_never_zero(run):
    result = usage_summary(run.load())
    assert result["coverage"] == "incomplete"
    assert result["missing_roles"] == ["coordinator"]
    assert result["providers"]["codex"]["tokens"]["input_tokens"] is None


def test_usage_reimport_is_idempotent_and_cross_id_double_count_is_rejected(run, tmp_path):
    trace = tmp_path / "usage.json"
    trace.write_text(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 100, "output_tokens": 20}}))
    kwargs = dict(provider="codex", role="coordinator", trace=trace, measurement_id="turn-1", actual_model="gpt-fixture")
    import_usage(run, **kwargs)
    import_usage(run, **kwargs)
    assert len(run.load()["usage"]) == 1
    with pytest.raises(CrewError, match="already counted"):
        import_usage(run, **{**kwargs, "measurement_id": "turn-2"})


def test_public_export_excludes_private_text_argv_paths_and_terminal_content(run, tmp_path):
    manifest = run.load()
    manifest["task"]["prompt"] = "PRIVATE_PROMPT_SENTINEL sk-live-secret"
    manifest["decision"] = {"reason": "PRIVATE_DECISION_SENTINEL"}
    manifest["task"]["checks"][0]["argv"].append("PRIVATE_ARGV_SENTINEL")
    run.save(manifest)
    run.append("dispatch.finished", {"role": "builder", "status": "settled", "elapsed_s": 1.2,
                                      "terminal": "PRIVATE_TERMINAL_SENTINEL", "path": str(run.path)})
    destination = tmp_path / "export"
    export_public(run, destination)
    text = ''.join(file.read_text() for file in destination.iterdir())
    assert "PRIVATE_" not in text
    assert "sk-live-secret" not in text
    assert str(run.path) not in text
    assert "incomplete" in text


def test_pair_preparation_is_matched_and_never_starts_feature_agents(repo, task):
    folder, pair = prepare_pair(repo, task, codex_model="gpt-fixture")
    assert pair["state"] == "PREPARED_NOT_STARTED"
    assert pair["feature_execution_started"] is False
    report = compare_pair(folder / "pair.json")
    assert report["codex_elapsed_divided_by_crew_elapsed"] is None
    assert report["quality_eligible_for_timing_comparison"] is False
    assert report["arms"]["crew"]["spec_hash"] == report["arms"]["codex"]["spec_hash"]
    assert report["arms"]["crew"]["base_commit"] == report["arms"]["codex"]["base_commit"]


def test_process_timeout_is_not_a_success(tmp_path):
    result = run_command([sys.executable, "-c", "import time; time.sleep(10)"], cwd=tmp_path,
                         log_dir=tmp_path / "timeout", timeout_s=0.05)
    assert result.timed_out
    assert result.exit_code != 0
    assert result.elapsed_s < 2


def test_command_arguments_are_literal_without_shell_interpolation(tmp_path):
    sentinel = tmp_path / "should-not-exist"
    literal = f"$(touch {sentinel})"
    result = run_command([sys.executable, "-c", "import sys; print(sys.argv[1])", literal],
                         cwd=tmp_path, log_dir=tmp_path / "literal", timeout_s=5)
    assert not sentinel.exists()
    assert Path(result.stdout).read_text().strip() == literal


def test_benchmark_launch_submits_both_coordinators_in_parallel(repo, task):
    import threading
    from conftest import FakeHerdr
    from student_crew.storage import RunStore
    from student_crew.workflow import bind
    folder, pair = prepare_pair(repo, task, codex_model="gpt-fixture")
    transports = {}
    barrier = threading.Barrier(2)
    for mode, path in pair["arms"].items():
        store = RunStore(path)
        transport = FakeHerdr(store.load()["worktree"])
        for role in (("coordinator", "builder", "reviewer") if mode == "crew" else ("coordinator",)):
            target = transport.add(role, "w-fixture:p-" + mode + "-" + role)
            bind(store, role=role, target=target, transport=transport)
        transport.behavior = lambda *args: barrier.wait(timeout=3)
        transports[mode] = transport
    result = launch_pair(folder / "pair.json", instruction="Synthetic concurrency fixture; not a real feature",
                         transport_factory=lambda mode: transports[mode])
    assert result["state"] == "ARMS_SETTLED_AWAITING_DECISIONS"
    assert result["errors"] == {}
    assert all(len(transport.prompts) == 1 for transport in transports.values())
    assert compare_pair(folder / "pair.json")["codex_elapsed_divided_by_crew_elapsed"] is None


def test_missing_benchmark_worker_prevents_both_arms_starting(repo, task):
    from conftest import FakeHerdr
    folder, pair = prepare_pair(repo, task, codex_model="gpt-fixture")
    transports = {}
    for mode, path in pair["arms"].items():
        from student_crew.storage import RunStore
        transport = FakeHerdr(RunStore(path).load()["worktree"])
        transports[mode] = transport
    with pytest.raises(CrewError, match="Bind"):
        launch_pair(folder / "pair.json", instruction="fixture", transport_factory=lambda mode: transports[mode])
    assert all(not transport.prompts for transport in transports.values())
    assert json.loads((folder / "pair.json").read_text())["feature_execution_started"] is False


def test_test_runner_terminates_orphaned_background_children(tmp_path):
    import time
    sentinel = tmp_path / "escaped-background-write"
    child = "import time; time.sleep(0.5); open(" + repr(str(sentinel)) + ",'w').write('bad')"
    parent = "import subprocess,sys; subprocess.Popen([sys.executable,'-c'," + repr(child) + "])"
    result = run_command([sys.executable, "-c", parent], cwd=tmp_path,
                         log_dir=tmp_path / "background", timeout_s=3)
    assert result.orphaned_children
    time.sleep(0.6)
    assert not sentinel.exists()


def test_cleanup_permission_refusal_cannot_become_a_passing_check(run, monkeypatch):
    import signal
    from student_crew.workflow import verify
    (Path(run.load()["worktree"]) / "app.py").write_text("value = 2\n")
    def denied(group, sig):
        if sig == signal.SIGTERM:
            raise PermissionError("synthetic cleanup refusal")
        # Conservatively simulate an owned group still present after command exit.
    monkeypatch.setattr("student_crew.process.os.killpg", denied)
    checked = verify(run)
    assert not checked["passed"]
    assert checked["checks"][0]["exit_code"] is None
    assert "cleanup is unconfirmed" in checked["checks"][0]["error"]


def test_child_termination_gets_a_grace_period_after_leader_exit(monkeypatch):
    import signal
    from student_crew.process import _stop_group
    signals = []
    probes = 0
    def killpg(group, sig):
        nonlocal probes
        signals.append(sig)
        if sig == 0:
            probes += 1
            if probes >= 2:
                raise ProcessLookupError()
        if sig == signal.SIGKILL:
            pytest.fail("A group that exits during grace must not receive SIGKILL")
    class ExitedLeader:
        pid = 123456
        def poll(self):
            return 0
        def wait(self, **kwargs):
            return 0
    monkeypatch.setattr("student_crew.process.os.killpg", killpg)
    _stop_group(ExitedLeader())
    assert signals[0] == signal.SIGTERM
    assert probes >= 2


def test_free_text_cannot_enter_public_status_field(run, tmp_path):
    value = run.load()
    value["status"] = "PRIVATE_SECRET_SENTINEL"
    run.save(value)
    with pytest.raises(CrewError, match="free-text"):
        export_public(run, tmp_path / "export")


def test_provider_cannot_be_mislabeled_as_another_role(run, tmp_path):
    trace = tmp_path / "trace.json"
    trace.write_text('{}')
    with pytest.raises(CrewError, match="does not match"):
        import_usage(run, provider="codex", role="builder", trace=trace,
                     measurement_id="call-1", actual_model="gpt-fixture")


def test_human_note_content_stays_private_but_kind_is_exported(run, tmp_path):
    from student_crew.workflow import annotate
    note = tmp_path / "note.txt"
    note.write_text("PRIVATE_APPROVAL_SENTINEL")
    annotate(run, kind="human_approval", note_file=note)
    export_public(run, tmp_path / "public")
    text = ''.join(file.read_text() for file in (tmp_path / "public").iterdir())
    assert "PRIVATE_APPROVAL_SENTINEL" not in text
    assert "human_approval" in text
