"""Tests run the real crew code against real temporary git repos and a fake `herdr`
binary whose agents are controlled through a JSON state file."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import textwrap

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

FAKE_HERDR = textwrap.dedent(r'''
    #!/usr/bin/env python3
    import json, os, sys
    from pathlib import Path
    state_path = Path(os.environ["FAKE_HERDR_STATE"])
    s = json.loads(state_path.read_text()) if state_path.exists() else {"tabs": 0, "agents": {}, "calls": []}
    args = sys.argv[1:]
    s["calls"].append(args)
    def out(result):
        state_path.write_text(json.dumps(s)); print(json.dumps({"id": "1", "result": result})); sys.exit(0)
    def fail(code, msg):
        state_path.write_text(json.dumps(s)); print(json.dumps({"error": {"code": code, "message": msg}}), file=sys.stderr); sys.exit(1)
    cmd = args[:2]
    if cmd == ["tab", "create"]:
        s["tabs"] += 1; n = s["tabs"]
        out({"type": "tab_created", "tab": {"tab_id": f"w1:t{n}"}, "root_pane": {"pane_id": f"w1:p{n}"}})
    if cmd == ["agent", "start"]:
        name, pane = args[2], args[args.index("--pane") + 1]
        if s.get("shell_not_ready", 0):
            s["shell_not_ready"] -= 1
            if s.get("ambiguous_start"):
                s["agents"][name] = {"name": name, "pane_id": pane, "agent_status": "working"}
            fail("invalid_params", "pane is not an available shell")
        if s.get("start_blocked"):
            s["agents"][name] = {"name": name, "pane_id": pane, "agent_status": "blocked", "completion_seq": 0}
            fail("agent_not_ready", "agent is blocked")
        s["agents"][name] = {"name": name, "pane_id": pane, "agent_status": "idle", "completion_seq": 0,
                             "argv": args[args.index("--") + 1:]}
        out({"type": "agent_started", "agent": s["agents"][name], "argv": []})
    if cmd == ["agent", "prompt"]:
        target = args[2]
        agent = next((a for a in s["agents"].values() if target in (a["name"], a["pane_id"])), None)
        if agent is None: fail("agent_not_found", target)
        agent.setdefault("prompts", []).append(args[3])
        if "--wait" in args:
            agent["completion_seq"] += 1
            agent["agent_status"] = "done"
        elif agent["name"] != "coordinator":
            agent["agent_status"] = "working"
        out({"type": "agent_prompted", "agent": agent})
    if cmd == ["agent", "list"]:
        out({"type": "agent_list", "agents": list(s["agents"].values())})
    if cmd == ["pane", "process-info"]:
        pane = args[args.index("--pane") + 1]
        out({"type": "pane_process_info", "process_info": {"pane_id": pane}})
    if cmd == ["tab", "close"]:
        s.setdefault("closed", []).append(args[2])
        for k in [k for k, a in s["agents"].items() if a["pane_id"].replace("p", "t") == args[2]]:
            del s["agents"][k]
        out({"type": "ok"})
    if cmd in (["pane", "run"], ["notification", "show"]):
        out({"type": "ok"})
    fail("invalid_params", "unsupported " + " ".join(args))
''').lstrip()


class Fake:
    def __init__(self, path: Path):
        self.path = path

    @property
    def state(self):
        return json.loads(self.path.read_text())

    def edit(self, fn):
        s = self.state
        fn(s)
        self.path.write_text(json.dumps(s))

    def finish(self, name):
        """Simulate an agent completing a turn."""
        def go(s):
            a = s["agents"][name]
            a["agent_status"] = "idle"
            a["completion_seq"] = a.get("completion_seq", 0) + 1
        self.edit(go)

    def calls(self, *prefix):
        return [c for c in self.state["calls"] if c[:len(prefix)] == list(prefix)]


@pytest.fixture
def env(tmp_path, monkeypatch):
    if os.name == "nt":  # Windows cannot run an extensionless script; crew runs a .py fake with Python
        fake = tmp_path / "herdr.py"
        fake.write_text(FAKE_HERDR)
    else:
        fake = tmp_path / "herdr"
        fake.write_text(FAKE_HERDR)
        fake.chmod(0o755)
    state = tmp_path / "herdr.json"
    state.write_text(json.dumps({"tabs": 0, "agents": {
        "coordinator": {"name": "coordinator", "pane_id": "w1:p0", "agent_status": "idle", "completion_seq": 0}},
        "calls": []}))
    crew_home = tmp_path / "crewhome"
    (crew_home / "config").mkdir(parents=True)
    shutil.copyfile(ROOT / "config/agents.json", crew_home / "config/agents.json")
    (crew_home / "prompts").mkdir()
    for kind in ("build", "review", "scout", "test"):
        path = f"prompts/{kind}.md"
        shutil.copyfile(ROOT / path, crew_home / path)
    # Existing workflow fixtures exercise Herdr's fake transport. Production now
    # defaults to the separate Codex queue, covered by the queue tests below.
    config_path = crew_home / "config" / "agents.json"
    fixture_config = json.loads(config_path.read_text())
    fixture_config["wake"]["mode"] = "herdr"
    fixture_config["quota"] = {"check_before_spawn": False}
    config_path.write_text(json.dumps(fixture_config))
    repo = tmp_path / "app"
    repo.mkdir()
    for cmd in (["init", "-q", "-b", "main"], ["config", "user.email", "t@example.com"], ["config", "user.name", "t"]):
        subprocess.run(["git", "-C", str(repo), *cmd], check=True)
    (repo / "app.py").write_text("print('hi')\n")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "init"], check=True)
    monkeypatch.setenv("CREW_HERDR", str(fake))
    monkeypatch.setenv("FAKE_HERDR_STATE", str(state))
    monkeypatch.setenv("CREW_HOME", str(crew_home))
    monkeypatch.setenv("CREW_WORKTREES", str(tmp_path / "worktrees"))
    monkeypatch.setenv("CREW_NO_AUTOWATCH", "1")
    monkeypatch.setenv("AGY_SETTINGS_PATH", str(tmp_path / "gemini-settings.json"))
    monkeypatch.setenv("CREW_PRIVATE_DIR", str(tmp_path / "private"))
    monkeypatch.setenv("HERDR_ENV", "1")
    monkeypatch.setenv("HERDR_PANE_ID", "w1:p0")
    from student_crew import crew
    return crew, Fake(state), repo


def coordinator_messages(fake):
    return fake.state["agents"]["coordinator"].get("prompts", [])


def test_watcher_refuses_second_owner_before_registering(env):
    crew, _, _ = env
    registration = crew.state_dir() / "watch.json"
    with crew.state_lock("watcher", timeout=0):
        competing = subprocess.run([sys.executable, str(ROOT / "bin/crew.py"), "watch", "--coordinator", "w1:p0", "--once"],
                                   capture_output=True, text=True, timeout=10)
        assert competing.returncode == 2
        assert "already holds this lock" in competing.stderr
        assert not registration.exists()

    crew.watch("w1:p0", once=True)
    assert json.loads(registration.read_text()) == {}


@pytest.mark.skipif(os.name != "nt", reason="Windows npm command lookup")
def test_windows_codex_queue_npm_shim(env, tmp_path, monkeypatch):
    crew, _, _ = env
    if not shutil.which("node"):
        pytest.skip("Node unavailable")
    tools = tmp_path / "npm tools"
    entry = tools / "node_modules" / "@openai" / "codex" / "bin" / "codex.js"
    entry.parent.mkdir(parents=True)
    entry.write_text("require('fs').writeFileSync(process.env.CREW_QUEUE_CAPTURE, JSON.stringify(process.argv.slice(2)));", encoding="utf-8")
    # This wrapper must not run: cmd.exe would reinterpret notification text.
    (tools / "codex.cmd").write_text("@exit /b 88\n")
    captured = tmp_path / "queue.json"
    monkeypatch.setenv("PATH", str(tools) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("CREW_QUEUE_CAPTURE", str(captured))
    message = 'Ready: "quoted" & literal %PATH%\nsecond line'
    token = tmp_path / "token"
    token.write_text("test-token")
    thread = "00000000-0000-4000-8000-000000000001"
    crew.notify(message)
    assert crew.deliver("w1:p0", [], {"wake": {"mode": "codex-queue", "codex_thread": thread,
                        "codex_remote": "ws://127.0.0.1:9876", "codex_token_file": str(token), "desktop_notification": False}})
    assert json.loads(captured.read_text(encoding="utf-8")) == ["queue", "--remote", "ws://127.0.0.1:9876",
                        "--remote-auth-token-env", "CREW_CODEX_SERVER_TOKEN", "--thread", thread, "--message", "[crew] " + message]


def write_report(task, text="Status: done\nSummary: ok\n"):
    Path(task["report"]).write_text(text)


def test_queue_targets_bound_session_without_typing_and_keeps_failed_updates(env, tmp_path, monkeypatch):
    crew, fake, _ = env
    from student_crew import coordinator
    token = tmp_path / "queue token"
    token.write_text("test-token")
    capture = tmp_path / "queue capture.json"
    sender = tmp_path / "queue.py"
    sender.write_text("import json, os, pathlib, sys\n"
                      "pathlib.Path(os.environ['CREW_QUEUE_CAPTURE']).write_text(json.dumps({"
                      "'argv':sys.argv[1:], 'token':os.environ.get('CREW_CODEX_SERVER_TOKEN')}))\n"
                      "sys.exit(int(os.environ.get('CREW_QUEUE_EXIT','0')))\n")
    monkeypatch.setattr(crew, "codex_command", lambda: [sys.executable, str(sender)])
    monkeypatch.setenv("CREW_QUEUE_CAPTURE", str(capture))
    monkeypatch.setenv("CODEX_THREAD_ID", "unrelated-old-chat")
    monkeypatch.setenv("CREW_CODEX_REMOTE", "ws://127.0.0.1:9999")
    monkeypatch.setenv("CREW_CODEX_TOKEN_FILE", str(tmp_path / "expired"))
    wake = {"mode": "codex-queue", "codex_thread": "00000000-0000-4000-8000-000000000001",
            "codex_remote": "ws://127.0.0.1:1234", "codex_token_file": str(token), "desktop_notification": False}
    crew.notify('Report ready: "quoted"\nsecond line')
    assert crew.deliver("w1:p0", [], {"wake": wake})
    received = json.loads(capture.read_text())
    assert received["argv"] == ["queue", "--remote", wake["codex_remote"], "--remote-auth-token-env",
                                "CREW_CODEX_SERVER_TOKEN", "--thread", wake["codex_thread"],
                                "--message", '[crew] Report ready: "quoted"\nsecond line']
    assert received["token"] == "test-token"
    assert not fake.calls("agent", "prompt")
    assert not json.loads((crew.state_dir() / "outbox.json").read_text())
    monkeypatch.setenv("CREW_QUEUE_EXIT", "1")
    crew.notify("Still pending")
    before = (crew.state_dir() / "outbox.json").read_bytes()
    with pytest.raises(crew.CrewError, match="queue failed"):
        crew.deliver("w1:p0", [], {"wake": wake})
    assert (crew.state_dir() / "outbox.json").read_bytes() == before
    assert not fake.calls("agent", "prompt")


def test_queue_binding_is_forwarded_and_rebound_before_dispatch(env, tmp_path, monkeypatch):
    crew, _, repo = env
    cfg = crew.config()
    cfg["wake"]["mode"] = "codex-queue"
    monkeypatch.setattr(crew, "config", lambda: cfg)
    for key in ("CODEX_THREAD_ID", "CREW_CODEX_REMOTE", "CREW_CODEX_TOKEN_FILE"):
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(crew.CrewError, match="Queued updates need"):
        crew.spawn("unbound", "agy", str(repo), "scout", "Read README")
    assert not crew.task_file("unbound").exists()
    token = tmp_path / "token"
    token.write_text("test-token")
    thread = "00000000-0000-4000-8000-000000000002"
    monkeypatch.setenv("CODEX_THREAD_ID", thread)
    monkeypatch.setenv("CREW_CODEX_REMOTE", "ws://127.0.0.1:1234")
    monkeypatch.setenv("CREW_CODEX_TOKEN_FILE", str(token))
    args, _ = crew.watcher_launch("w1:p0")
    assert f"CREW_WATCH_CODEX_THREAD={thread}" in args
    assert f"CREW_CODEX_TOKEN_FILE={token}" in args
    crew.write_json(crew.state_dir() / "watch.json", {"pid": 42, "coordinator": "w1:p9", "wake": {}})
    monkeypatch.setattr(crew, "watcher_pid", lambda: 42)
    with pytest.raises(crew.CrewError, match="another Codex session"):
        crew.spawn("wrong-session", "agy", str(repo), "scout", "Read README")
    assert not crew.task_file("wrong-session").exists()
    crew.notify("Keep this update")
    before = (crew.state_dir() / "outbox.json").read_bytes()
    watch_before = (crew.state_dir() / "watch.json").read_bytes()
    with pytest.raises(crew.CrewError, match="inside the destination coordinator"):
        crew.rebind("w2:p2")
    assert (crew.state_dir() / "watch.json").read_bytes() == watch_before
    assert (crew.state_dir() / "outbox.json").read_bytes() == before
    crew.rebind()
    binding = json.loads((crew.state_dir() / "watch.json").read_text())
    assert binding["coordinator"] == "w1:p0" and binding["wake"]["codex_thread"] == thread
    assert (crew.state_dir() / "outbox.json").read_bytes() == before
    assert "test-token" not in (crew.state_dir() / "watch.json").read_text()


def test_spawn_creates_branch_worktree_brief_and_starts_agent(env):
    crew, fake, repo = env
    task = crew.spawn("login-fix", "kiro", str(repo), "build", "Fix the login bug")
    wt = Path(task["worktree"])
    assert wt.is_dir() and task["branch"] == "crew/login-fix"
    assert "crew/login-fix" in subprocess.run(["git", "-C", str(repo), "branch"], capture_output=True, text=True).stdout
    brief = (wt / ".crew" / "login-fix.brief.md").read_text()
    assert "Fix the login bug" in brief and "{{" not in brief
    assert "/.crew/" in (repo / ".git" / "info" / "exclude").read_text()
    agent = fake.state["agents"]["kiro-build-login-fix"]
    assert agent["argv"] == [
        "chat", "--v3", "--trust-workspace", "--model", "claude-opus-5.5",
        "--effort", "xhigh", "--trust-all-tools",
    ]
    assert agent["prompts"] == [crew.kickoff(task)]
    assert task["phase"] == "working"
    assert task["name"] == "kiro-build-login-fix"
    assert task["tab_label"] == "kiro-build-login-fix"
    tab_calls = fake.calls("tab", "create")
    assert tab_calls[0][tab_calls[0].index("--label") + 1] == "kiro-build-login-fix"
    assert crew.load("login-fix")["phase"] == "working"
    assert subprocess.run(["git", "-C", str(wt), "status", "--porcelain"], capture_output=True, text=True).stdout == ""


def test_model_selection_affects_future_worker_launches_and_preserves_local_profiles(env, capsys):
    crew, fake, repo = env
    local = crew.home() / "config" / "agents.local.json"
    override = {
        "agents": {"kiro": {
            "kind": "kiro",
            "args": ["chat", "--trust-workspace", "--model=claude-opus-5.5", "--effort=xhigh", "--trust-all-tools"],
            "start_timeout_ms": 12345,
        }},
        "trust_agy_worktrees": False,
    }
    local.write_text(json.dumps(override), encoding="utf-8")
    initial = crew.spawn("initial", "kiro", str(repo), "build", "Check the old settings")
    assert crew.main(["models", "--agent", "kiro", "--effort", "high"]) == 0
    assert "claude-opus-5.5 · effort high" in capsys.readouterr().out
    assert crew.main(["models", "--agent", "agy", "--effort", "xhigh"]) == 0
    assert "gemini-4-hydrogen-xhigh · effort xhigh" in capsys.readouterr().out
    assert crew.main(["models", "--agent", "agy", "--model", "claude-opus-5-5"]) == 2
    assert "--quota-group" in capsys.readouterr().err

    saved = json.loads(local.read_text(encoding="utf-8"))
    assert saved.pop("models") == {
        "kiro": {"effort": "high"},
        "agy": {"model": "gemini-4-hydrogen-xhigh", "effort": "xhigh"},
    }
    assert saved == override
    next_kiro = crew.spawn("next-kiro", "kiro", str(repo), "build", "Check the new settings")
    next_agy = crew.spawn("next-agy", "agy", str(repo), "scout", "Read the README")
    launched = fake.state["agents"]
    assert "--effort=xhigh" in launched[initial["name"]]["argv"]
    assert launched[next_kiro["name"]]["argv"] == [
        "chat", "--trust-workspace", "--model=claude-opus-5.5", "--trust-all-tools", "--effort", "high",
    ]
    assert launched[next_agy["name"]]["argv"] == ["--mode=auto", "--model", "gemini-4-hydrogen-xhigh", "--effort", "xhigh"]
    assert crew.config()["agents"]["agy-unattended"]["args"][1] == "gemini-4-hydrogen-high"
    assert crew.main(["models", "--agent", "kiro", "--reset"]) == 0
    assert crew.config()["agents"]["kiro"] == override["agents"]["kiro"]


def test_spawn_refuses_outside_herdr_and_bad_ids(env, monkeypatch):
    crew, fake, repo = env
    with pytest.raises(crew.CrewError, match="lowercase"):
        crew.spawn("Bad_ID", "agy", str(repo), "build", "x")
    with pytest.raises(crew.CrewError, match="Unknown agent"):
        crew.spawn("ok", "claude", str(repo), "build", "x")
    monkeypatch.delenv("HERDR_ENV")
    with pytest.raises(crew.CrewError, match="inside a Herdr pane"):
        crew.spawn("ok", "agy", str(repo), "build", "x")


def test_build_finish_chains_to_agy_review_then_wakes_coordinator_once(env):
    crew, fake, repo = env
    task = crew.spawn("feat", "kiro", str(repo), "build", "Add a feature")
    crew.tick("w1:p0", crew.config())          # working, nothing to report
    assert coordinator_messages(fake) == []
    write_report(task)
    fake.finish("kiro-build-feat")
    crew.tick("w1:p0", crew.config())
    builder = crew.load("feat")
    assert builder["phase"] == "reviewing" and builder["reviewer"] == "feat-r"
    assert builder["reported_at"] > 0
    reviewer = crew.load("feat-r")
    assert reviewer["worktree"] == builder["worktree"] and not reviewer["owns_worktree"]
    assert reviewer["name"] == "agy-review-feat"
    assert reviewer["tab_label"] == "agy-review-feat"
    assert fake.state["agents"]["agy-review-feat"]["argv"] == [
        "--model", "gemini-4-hydrogen-high", "--effort", "high", "--mode=auto",
    ]
    assert coordinator_messages(fake) == []     # Codex is not woken between build and review
    write_report(reviewer, "Verdict: approve\n")
    fake.finish("agy-review-feat")
    crew.tick("w1:p0", crew.config())
    msgs = coordinator_messages(fake)
    assert len(msgs) == 1 and "Feat: ready for review." in msgs[0] and msgs[0].startswith("[crew]")
    assert crew.load("feat")["phase"] == "reviewed"
    assert crew.load("feat")["reviewed_at"] == crew.load("feat-r")["reported_at"]
    crew.tick("w1:p0", crew.config())
    assert len(coordinator_messages(fake)) == 1  # no duplicate wakes


def test_fix_round_reprompts_existing_reviewer(env):
    crew, fake, repo = env
    task = crew.spawn("feat", "kiro", str(repo), "build", "Add a feature")
    write_report(task); fake.finish("kiro-build-feat"); crew.tick("w1:p0", crew.config())
    write_report(crew.load("feat-r"), "Verdict: changes-needed\n"); fake.finish("agy-review-feat"); crew.tick("w1:p0", crew.config())
    crew.send("feat", "Fix finding 1")
    assert fake.state["agents"]["kiro-build-feat"]["prompts"][-1] == "Fix finding 1"
    write_report(crew.load("feat")); fake.finish("kiro-build-feat"); crew.tick("w1:p0", crew.config())
    prompts = fake.state["agents"]["agy-review-feat"]["prompts"]
    assert len(prompts) == 2 and "Re-review" in prompts[-1]
    assert len(fake.calls("agent", "start")) == 2  # no third agent


def test_scout_finish_wakes_coordinator_directly(env):
    crew, fake, repo = env
    task = crew.spawn("map-auth", "agy", str(repo), "scout", "Map the auth flow")
    write_report(task); fake.finish("agy-research-map-auth"); crew.tick("w1:p0", crew.config())
    assert crew.load("map-auth")["phase"] == "reported"
    assert coordinator_messages(fake)[0] == "[crew] Map auth: report ready."
    assert not crew.task_file("map-auth-r").exists()


def test_stop_without_report_and_blocked_are_reported_once(env):
    crew, fake, repo = env
    crew.spawn("q", "agy", str(repo), "build", "Do it")
    fake.edit(lambda s: s["agents"]["agy-build-q"].update(agent_status="blocked"))
    crew.tick("w1:p0", crew.config()); crew.tick("w1:p0", crew.config())
    msgs = coordinator_messages(fake)
    assert len(msgs) == 1 and "waiting on an approval" in msgs[0] and "agy-build-q" in msgs[0]
    fake.finish("agy-build-q"); crew.tick("w1:p0", crew.config())
    assert crew.load("q")["phase"] == "waiting-report"
    assert len(coordinator_messages(fake)) == 1
    crew.tick("w1:p0", crew.config(), now=crew.load("q")["report_wait_started"] + 121)
    msgs = coordinator_messages(fake)
    assert len(msgs) == 2 and "no final report" in msgs[1] and "agy-build-q" in msgs[1]
    assert crew.load("q")["phase"] == "no-report"
    crew.tick("w1:p0", crew.config(), now=crew.load("q")["report_wait_started"] + 200)
    assert len(coordinator_messages(fake)) == 2


def test_wake_waits_while_coordinator_is_busy(env):
    crew, fake, repo = env
    task = crew.spawn("s", "agy", str(repo), "scout", "Look")
    fake.edit(lambda s: s["agents"]["coordinator"].update(agent_status="working"))
    write_report(task); fake.finish("agy-research-s"); crew.tick("w1:p0", crew.config())
    assert coordinator_messages(fake) == [] and json.loads((crew.state_dir() / "outbox.json").read_text())
    fake.edit(lambda s: s["agents"]["coordinator"].update(agent_status="idle"))
    crew.tick("w1:p0", crew.config())
    assert len(coordinator_messages(fake)) == 1


def test_blocked_startup_gets_brief_once_cleared(env):
    crew, fake, repo = env
    fake.edit(lambda s: s.update(start_blocked=True))
    task = crew.spawn("trust", "agy", str(repo), "test", "E2E the app")
    assert task["phase"] == "blocked"
    crew.tick("w1:p0", crew.config())
    assert "waiting on an approval" in coordinator_messages(fake)[0]
    fake.edit(lambda s: s["agents"]["agy-test-trust"].update(agent_status="idle"))
    crew.tick("w1:p0", crew.config())
    assert "trust.brief.md" in fake.state["agents"]["agy-test-trust"]["prompts"][0]
    assert crew.load("trust")["phase"] == "working"


def test_idle_right_after_prompt_is_not_mistaken_for_finished(env):
    crew, fake, repo = env
    crew.spawn("slow", "agy", str(repo), "build", "Do it", review=False)
    fake.edit(lambda s: s["agents"]["agy-build-slow"].update(agent_status="idle"))  # turn not started yet
    crew.tick("w1:p0", crew.config())
    assert crew.load("slow")["phase"] == "working" and coordinator_messages(fake) == []
    fake.edit(lambda s: s["agents"]["agy-build-slow"].update(agent_status="working"))
    crew.tick("w1:p0", crew.config())
    fake.finish("agy-build-slow")
    crew.tick("w1:p0", crew.config())
    assert crew.load("slow")["phase"] == "waiting-report"
    assert coordinator_messages(fake) == []


def test_prompt_that_never_starts_is_reported(env):
    crew, fake, repo = env
    task = crew.spawn("stuck", "agy", str(repo), "build", "Do it", review=False)
    fake.edit(lambda s: s["agents"]["agy-build-stuck"].update(agent_status="idle"))
    task = crew.load("stuck"); task["prompted_at"] -= 600; crew.save(task)
    crew.tick("w1:p0", crew.config())
    assert crew.load("stuck")["phase"] == "no-report"


def test_delayed_report_and_close_completions_survive_watcher_restart(env):
    crew, fake, repo = env
    a = crew.spawn("delay-a", "agy", str(repo), "scout", "Look")
    b = crew.spawn("delay-b", "agy", str(repo), "scout", "Look")
    for task in (a, b):
        fake.finish(task["name"])
    crew.tick("w1:p0", crew.config())
    assert coordinator_messages(fake) == []
    assert all(crew.load(t["id"])["phase"] == "waiting-report" for t in (a, b))
    # A fresh process uses only persisted state, not in-memory bookkeeping.
    for task in (a, b):
        write_report(task)
    result = subprocess.run([sys.executable, str(ROOT / "bin/crew.py"), "watch", "--once", "--coordinator", "w1:p0"],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    crew.tick("w1:p0", crew.config())
    messages = "\n".join(coordinator_messages(fake))
    assert messages.count("Delay a: report ready.") == messages.count("Delay b: report ready.") == 1
    assert "no final report" not in messages


def test_late_report_recovers_without_another_working_transition(env):
    crew, fake, repo = env
    task = crew.spawn("late", "agy", str(repo), "scout", "Look")
    fake.finish(task["name"])
    crew.tick("w1:p0", crew.config())
    crew.tick("w1:p0", crew.config(), now=crew.load("late")["report_wait_started"] + 121)
    assert crew.load("late")["phase"] == "no-report"
    write_report(task)
    crew.tick("w1:p0", crew.config())
    assert crew.load("late")["phase"] == "reported"
    assert "report ready" in coordinator_messages(fake)[-1]


def test_shell_start_race_retries_only_when_pane_is_unoccupied(env, monkeypatch):
    crew, fake, repo = env
    monkeypatch.setattr(crew.time, "sleep", lambda _: None)
    fake.edit(lambda s: s.update(shell_not_ready=2))
    crew.spawn("race", "agy", str(repo), "scout", "Look")
    assert len(fake.calls("agent", "start")) == 3
    fake.edit(lambda s: s.update(shell_not_ready=1, ambiguous_start=True))
    with pytest.raises(crew.CrewError, match="ambiguous"):
        crew.spawn("ambiguous", "agy", str(repo), "scout", "Look")
    assert len(fake.calls("agent", "start")) == 4


def test_followup_does_not_reuse_previous_report(env):
    crew, fake, repo = env
    task = crew.spawn("follow", "agy", str(repo), "scout", "Look")
    write_report(task); fake.finish(task["name"]); crew.tick("w1:p0", crew.config())
    crew.send("follow", "Look again")
    fake.finish(task["name"]); crew.tick("w1:p0", crew.config())
    assert crew.load("follow")["phase"] == "waiting-report"
    assert len(coordinator_messages(fake)) == 1


def test_quota_exhaustion_prevents_worktree_but_unknown_is_visible(env, monkeypatch, capsys):
    crew, _, repo = env
    cfg = crew.config(); cfg["quota"]["check_before_spawn"] = True
    monkeypatch.setattr(crew, "config", lambda: cfg)
    balance = {"provider": "agy", "checked_at": 0, "status": "known", "windows": [
        {"group": "Gemini Models", "window": "weekly", "remaining_fraction": 0, "reset_at": "2099-01-01T00:00:00+00:00"}]}
    monkeypatch.setattr(crew.quota, "read", lambda *a, **k: balance)
    with pytest.raises(crew.CrewError, match="exhausted"):
        crew.spawn("empty", "agy", str(repo), "scout", "Look")
    assert not crew.task_file("empty").exists()
    balance.update(status="unknown", reason="unavailable")
    assert crew.main(["spawn", "available", "--agent", "agy", "--repo", str(repo), "--kind", "scout", "--task", "Look"]) == 0
    assert "unknown" in capsys.readouterr().out


def test_archive_keeps_report_and_refuses_cleanup_over_budget(env, monkeypatch):
    crew, fake, repo = env
    task = crew.spawn("keep", "agy", str(repo), "scout", "Look")
    write_report(task, "Summary: Keep this exact report\n")
    cfg = crew.config(); cfg["archive"] = {"max_bytes": 1}
    monkeypatch.setattr(crew, "config", lambda: cfg)
    with pytest.raises(crew.CrewError, match="budget"):
        crew.done("keep")
    assert Path(task["worktree"]).is_dir() and not fake.state.get("closed")
    cfg["archive"]["max_bytes"] = 1_000_000
    crew.done("keep")
    assert not Path(task["worktree"]).exists()
    assert "Keep this exact report" in crew.report("keep")
    assert crew._report_fields(crew.load("keep"))["summary"] == "Keep this exact report"
    assert "Keep this exact report" in crew.summary()


def test_cleanup_keeps_ignored_local_files_outside_task_evidence(env):
    crew, fake, repo = env
    (repo / ".gitignore").write_text(".local-data/\n")
    crew.git(repo, "add", ".gitignore")
    crew.git(repo, "commit", "-m", "ignore local data")
    task = crew.spawn("ignored-file", "agy", str(repo), "test", "Inspect the project")
    cached = Path(task["worktree"]) / ".local-data" / "local.txt"
    cached.parent.mkdir()
    cached.write_text("keep this")
    assert crew.git(task["worktree"], "status", "--porcelain") == ""
    with pytest.raises(crew.CrewError, match="Git-ignored files outside .crew"):
        crew.done(task["id"])
    assert cached.read_text() == "keep this"
    assert not fake.calls("tab", "close")
    crew.done(task["id"], force=True)
    assert not cached.exists()


def test_cleanup_keeps_nonarchived_evidence_until_explicit_discard(env):
    crew, _, repo = env
    task = crew.spawn("evidence", "agy", str(repo), "scout", "Look")
    evidence = Path(task["worktree"]) / ".crew/screenshot.png"
    evidence.write_bytes(b"image")
    with pytest.raises(crew.CrewError, match="evidence"):
        crew.done("evidence")
    assert evidence.read_bytes() == b"image"
    crew.done("evidence", force=True)
    assert not evidence.exists()


def test_cleanup_preserves_report_and_evidence_written_during_shutdown(env, monkeypatch):
    crew, fake, repo = env
    task = crew.spawn("late-output", "agy", str(repo), "scout", "Look")
    write_report(task, "Summary: before shutdown\n")
    evidence = Path(task["report"]).parent / "late-evidence.txt"
    worker_pid = 1000
    finishing = False
    original_herdr = crew.herdr

    def herdr(*args, **kwargs):
        nonlocal finishing
        if args[:2] == ("pane", "process-info"):
            return {"process_info": {"pane_id": task["pane_id"], "foreground_processes": [{"pid": worker_pid}]}}
        result = original_herdr(*args, **kwargs)
        if args[:2] == ("tab", "close"):
            finishing = True
        return result

    def process_alive(pid):
        nonlocal finishing
        assert pid == worker_pid
        if finishing:
            write_report(task, "Summary: final output\n")
            evidence.write_text("saved during shutdown")
            finishing = False
            return True
        return False

    monkeypatch.setattr(crew, "herdr", herdr)
    monkeypatch.setattr(crew, "process_alive", process_alive)
    with pytest.raises(crew.CrewError, match="evidence"):
        crew.done(task["id"])
    assert evidence.read_text() == "saved during shutdown"
    assert crew.load(task["id"])["phase"] == "cleanup-pending"
    assert "final output" in crew.report(task["id"])
    assert fake.state["closed"] == [task["tab_id"]]
    evidence.rename(repo.parent / "saved-evidence.txt")
    crew.done(task["id"])
    assert "final output" in crew.report(task["id"])
    assert (repo.parent / "saved-evidence.txt").read_text() == "saved during shutdown"
    assert fake.state["closed"] == [task["tab_id"]]


def test_cleanup_refuses_to_remove_worktree_if_tab_close_fails(env, monkeypatch):
    crew, _, repo = env
    task = crew.spawn("close-fails", "agy", str(repo), "scout", "Look")
    write_report(task)
    original_herdr = crew.herdr

    def herdr(*args, **kwargs):
        if args[:2] == ("tab", "close"):
            raise crew.CrewError("Unable to close the worker tab", "timeout")
        return original_herdr(*args, **kwargs)

    monkeypatch.setattr(crew, "herdr", herdr)
    with pytest.raises(crew.CrewError, match="Unable to close"):
        crew.done(task["id"], force=True)
    assert Path(task["worktree"]).is_dir()
    assert Path(task["report"]).exists()
    assert crew.load(task["id"])["tab_id"] == task["tab_id"]


def test_cleanup_retry_waits_for_worker_after_tab_is_gone(env, monkeypatch):
    from itertools import count

    crew, fake, repo = env
    task = crew.spawn("lingering", "agy", str(repo), "scout", "Look")
    original_herdr = crew.herdr
    worker_pid = 7312
    running = True

    def herdr(*args, **kwargs):
        if args[:2] == ("pane", "process-info"):
            return {"process_info": {"pane_id": args[-1], "foreground_processes": [{"pid": worker_pid}]}}
        return original_herdr(*args, **kwargs)

    monkeypatch.setattr(crew, "herdr", herdr)
    monkeypatch.setattr(crew, "process_alive", lambda pid: pid == worker_pid and running)
    monkeypatch.setattr(crew.time, "monotonic", count(step=6).__next__)
    for _ in range(2):
        with pytest.raises(crew.CrewError, match="still running"):
            crew.done(task["id"], force=True)
        assert Path(task["worktree"]).is_dir()
        row = crew.load(task["id"])
        assert row["tab_id"] is None
        assert row["cleanup_pids"] == [worker_pid]

    with pytest.raises(crew.CrewError, match="cleanup-pending"):
        crew.send(task["id"], "Keep working")
    running = False
    crew.done(task["id"])
    assert not Path(task["worktree"]).exists()
    assert fake.state["closed"] == [task["tab_id"]]


def test_cleanup_retry_of_legacy_closed_task_needs_no_herdr(env):
    crew, fake, repo = env
    task = crew.spawn("already-closed", "agy", str(repo), "scout", "Look")
    write_report(task)
    crew.done(task["id"])
    closed = crew.load(task["id"])
    closed["tab_id"] = task["tab_id"]  # Old cleanup kept this stale ID.
    crew.save(closed)
    calls = fake.state["calls"]

    crew.done(task["id"])

    assert fake.state["calls"] == calls
    assert crew.load(task["id"])["archive"] == closed["archive"]


def test_computer_test_launch_uses_only_task_local_mcp_workspace(env, monkeypatch):
    from student_crew import computer
    crew, fake, repo = env
    monkeypatch.setattr(computer, "lcu_command", lambda: Path("fake-lcu"))
    monkeypatch.setattr(computer, "resolve_apps", lambda ids: {app: {"names": ["Calculator"]} for app in ids})
    with pytest.raises(crew.CrewError, match="AGY test"):
        crew.spawn("wrong", "kiro", str(repo), "test", "Look", computer_apps=["com.apple.calculator"])
    assert not crew.task_file("wrong").exists()
    task = crew.spawn("calculator", "agy-unattended", str(repo), "test", "Check 7+5", computer_apps=["com.apple.calculator"])
    args = fake.state["agents"][task["name"]]["argv"]
    directory = Path(task["worktree"]) / ".crew/computer"
    assert args[-2:] == ["--add-dir", str(directory)]
    assert "--settings" not in args
    assert "--dangerously-skip-permissions" in args and "--mode=auto" not in args
    cfg = json.loads((directory / ".agents/mcp_config.json").read_text())
    server = cfg["mcpServers"]["studentcrew-computer"]
    assert server["args"][-2:] == ["--allow-app", "com.apple.calculator"]
    assert server["env"] == {"CREW_LCU": "fake-lcu"}
    assert set(server["tools"]) == {*computer.OPERATIONS, "list_apps"}
    assert all(tool == {"eager": True} for tool in server["tools"].values())
    trusted = json.loads(crew.agy_settings_path().read_text())["trustedWorkspaces"]
    assert trusted == [str(Path(task["worktree"])), str(directory)]
    assert fake.state["agents"][task["name"]]["prompts"] == [
        "Reply READY. This startup check needs no tools or actions.",
        crew.kickoff(task),
    ]
    assert task["seq"] == 1
    assert "get_app_state before each action" in (Path(task["worktree"]) / ".crew/calculator.brief.md").read_text()
    crew.done("calculator")


@pytest.mark.parametrize("linked_path", [".crew", ".crew/computer/.agents", ".crew/computer/.agents/mcp_config.json"])
def test_spawn_preserves_files_behind_repo_links(env, tmp_path, monkeypatch, linked_path):
    from student_crew import computer
    crew, fake, repo = env
    monkeypatch.setattr(computer, "lcu_command", lambda: Path("fake-lcu"))
    monkeypatch.setattr(computer, "resolve_apps", lambda ids: {app: {} for app in ids})
    outside = tmp_path / "existing"
    outside.mkdir()
    link = repo / linked_path
    link.parent.mkdir(parents=True, exist_ok=True)
    if linked_path == ".crew":
        target = outside
        protected = target / "linked.brief.md"
    elif link.name == ".agents":
        target = outside
        protected = target / "mcp_config.json"
    else:
        target = protected = outside / "mcp_config.json"
    protected.write_text("existing content")
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except OSError:
        pytest.skip("Symlink creation unavailable")
    subprocess.run(["git", "-C", str(repo), "add", "--", ".crew"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "tracked linked config"], check=True)
    with pytest.raises(crew.CrewError, match="recorded as failed"):
        crew.spawn("linked", "agy", str(repo), "test", "Look", computer_apps=["com.apple.calculator"])
    assert protected.read_text() == "existing content"
    assert not fake.calls("agent", "start")


@pytest.mark.parametrize("linked_dir", [False, True])
def test_reports_refuse_linked_worktree_paths(env, tmp_path, linked_dir):
    crew, fake, repo = env
    outside = tmp_path / "outside"
    outside.mkdir()
    protected = outside / "leak.report.md"
    protected.write_text("Summary: private marker\n")
    link = repo / ".crew"
    if not linked_dir:
        link.mkdir()
        link /= protected.name
    try:
        link.symlink_to(outside if linked_dir else protected, target_is_directory=linked_dir)
    except OSError:
        pytest.skip("Symlink creation unavailable")
    subprocess.run(["git", "-C", str(repo), "add", "--", ".crew"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "tracked report link"], check=True)
    with pytest.raises(crew.CrewError, match="recorded as failed"):
        crew.spawn("leak", "agy", str(repo), "scout", "Look")

    with pytest.raises(crew.CrewError, match="Expected a (local|regular)"):
        crew.report("leak")
    task = crew.load("leak")
    assert not crew.report_is_fresh(task)
    task["phase"] = "reported"
    crew.save(task)
    assert "private marker" not in crew.summary()
    assert not fake.calls("agent", "start")


def test_agy_trust_preserves_settings_symlink(env, tmp_path):
    crew, _, repo = env
    target = tmp_path / "dotfiles" / "agy.json"
    target.parent.mkdir()
    target.write_text('{"keep": true}\n')
    link = tmp_path / "settings.json"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("Symlink creation unavailable")

    assert crew.trust_agy_worktree(repo, settings_path=link)
    assert link.is_symlink()
    assert json.loads(target.read_text()) == {"keep": True, "trustedWorkspaces": [str(repo.resolve())]}
    assert not link.with_suffix(".json.lock").exists()


def test_report_and_done(env):
    crew, fake, repo = env
    task = crew.spawn("feat", "agy", str(repo), "build", "Add hello", review=False)
    wt = Path(task["worktree"])
    (wt / "hello.py").write_text("print('hello')\n")
    subprocess.run(["git", "-C", str(wt), "add", "hello.py"], check=True)
    subprocess.run(["git", "-C", str(wt), "commit", "-qm", "hello"], check=True)
    write_report(task, "Status: done\nSummary: added hello\n")
    text = crew.report("feat")
    assert "added hello" in text and "hello.py" in text
    message = crew.done("feat")
    assert crew.load("feat")["closed_at"] > 0
    assert not wt.exists() and "branch crew/feat kept" in message
    assert "crew/feat" in subprocess.run(["git", "-C", str(repo), "branch"], capture_output=True, text=True).stdout
    assert "w1:t1" in fake.state["closed"]
    assert "no open tasks" in crew.status()


def test_done_refuses_uncommitted_work_and_drops_empty_branch(env):
    crew, fake, repo = env
    task = crew.spawn("tmp", "agy", str(repo), "build", "x", review=False)
    (Path(task["worktree"]) / "draft.txt").write_text("wip")
    with pytest.raises(crew.CrewError, match="uncommitted"):
        crew.done("tmp")
    assert "no commits" in crew.done("tmp", force=True)
    assert "crew/tmp" not in subprocess.run(["git", "-C", str(repo), "branch"], capture_output=True, text=True).stdout


def test_cli_status_and_doctor_run(env, capsys):
    crew, fake, repo = env
    assert crew.main(["status"]) == 0
    assert crew.main(["doctor"]) == 0
    assert "agents: kiro, agy, agy-unattended" in capsys.readouterr().out
    assert crew.main(["report", "nope"]) == 2


def test_summary_distinguishes_review_results_and_preserves_pending_messages(env, tmp_path, monkeypatch):
    crew, fake, repo = env
    now = 2000000000.0
    monkeypatch.setattr(crew.time, "time", lambda: now)

    def record(tid, phase, text="", **extra):
        path = tmp_path / f"{tid}.report.md"
        if text:
            path.write_text(text)
        task = {"id": tid, "created": now - 200000, "phase": phase, "kind": "build",
                "repo": str(repo), "target_branch": "main", "report": str(path), **extra}
        crew.save(task)

    record("approved", "reviewed", "Summary: Fixed login\n", reviewer="approved-r")
    record("approved-r", "reported", "Verdict: approve\n", kind="review", parent="approved")
    record("fix-needed", "reviewed", reviewer="fix-needed-r")
    record("fix-needed-r", "reported", "Verdict: changes-needed\n", kind="review", parent="fix-needed")
    record("missing-review", "reviewed", reviewer="missing-r")
    record("question", "reported", "Status: needs-decision\nSummary: Choose a storage limit\n", kind="scout")
    record("running", "working")
    record("review-stalled", "reviewing", reviewer="review-stalled-r")
    record("review-stalled-r", "exited", kind="review", parent="review-stalled")
    record("closed-now", "closed", closed_at=now - 100)
    record("closed-old", "closed", closed_at=now - 100000)
    record("merged-now", "closed", merged={"into": "main", "at": now - 100})
    crew.notify("Unsent completion", task_id="question")
    before = {p.name: p.read_bytes() for p in crew.state_dir().rglob("*.json")}
    calls = list(fake.state["calls"])

    text = crew.summary()

    assert "approved ·" in text and "review approved; not merged" in text and "Fixed login" in text
    assert "fix-needed ·" in text and "review: changes-needed" in text
    assert "missing-review ·" in text and "verdict unavailable" in text
    assert "worker reported needs-decision" in text and "Choose a storage limit" in text
    assert "running ·" in text  # open work remains visible regardless of age
    assert "review-stalled ·" in text.split("Needs attention", 1)[1].split("\n\n", 1)[0]
    assert "reviewer exited" in text
    assert "- review-stalled-r ·" not in text
    assert "closed-now ·" in text and "merged-now ·" in text and "closed-old ·" not in text
    assert "- approved-r ·" not in text and "- fix-needed-r ·" not in text
    assert "1 coordinator update(s) still queued" in text
    assert before == {p.name: p.read_bytes() for p in crew.state_dir().rglob("*.json")}
    assert fake.state["calls"] == calls  # no prompts, live queries or other Herdr operations


def test_summary_cli_limits_output_and_leaves_bad_records_untouched(env, capsys):
    crew, fake, repo = env
    for tid in ("first", "second"):
        crew.save({"id": tid, "created": 1, "phase": "working", "kind": "scout", "repo": str(repo)})
    broken = crew.state_dir() / "tasks" / "broken.json"
    broken.write_text("{unfinished")
    assert crew.main(["summary", "--hours", "168", "--limit", "1"]) == 0
    output = capsys.readouterr().out
    assert "past 168 hours" in output and "In progress (2)" in output and "1 more" in output
    assert "broken.json" in output and broken.read_text() == "{unfinished"
    assert fake.state["calls"] == []
    assert crew.main(["summary", "--hours", "0"]) == 2
    assert "must be positive" in capsys.readouterr().err


def test_worker_name_and_label_canonical_and_shortening():
    from student_crew import crew
    herdr_pattern = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")

    # 1. Canonical examples from brief
    name, tab = crew.worker_name_and_label("login", "kiro", "build")
    assert name == "kiro-build-login" and tab == "kiro-build-login"

    name, tab = crew.worker_name_and_label("student-offers", "agy", "scout")
    assert name == "agy-research-student-offers" and tab == "agy-research-student-offers"

    name, tab = crew.worker_name_and_label("login-r", "agy", "review", parent={"id": "login"})
    assert name == "agy-review-login" and tab == "agy-review-login"

    name, tab = crew.worker_name_and_label("e2e", "agy", "test")
    assert name == "agy-test-e2e" and tab == "agy-test-e2e"

    # 2. 24-character task IDs and long name shortening
    long_tid1 = "twenty-four-character-01"
    long_tid2 = "twenty-four-character-02"
    assert len(long_tid1) == 24 and len(long_tid2) == 24

    for agent in ("kiro", "agy", "agy-unattended"):
        for kind in ("build", "scout", "review", "test"):
            parent = {"id": long_tid1} if kind == "review" else None
            n1, t1 = crew.worker_name_and_label(long_tid1, agent, kind, parent=parent)
            parent2 = {"id": long_tid2} if kind == "review" else None
            n2, t2 = crew.worker_name_and_label(long_tid2, agent, kind, parent=parent2)

            assert len(n1) <= 32 and len(t1) <= 32
            assert len(n2) <= 32 and len(t2) <= 32
            assert herdr_pattern.fullmatch(n1), f"Invalid Herdr agent name: {n1}"
            assert herdr_pattern.fullmatch(n2), f"Invalid Herdr agent name: {n2}"
            # Deterministic
            assert crew.worker_name_and_label(long_tid1, agent, kind, parent=parent)[0] == n1
            # Collision-resistant: distinct tasks produce distinct names
            assert n1 != n2, f"Collision between {long_tid1} and {long_tid2}: {n1}"

    # 3. Custom profiles and sanitization
    n, t = crew.worker_name_and_label("task-1", "My_Custom_Profile_Very_Long", "scout")
    assert len(n) <= 32
    assert herdr_pattern.fullmatch(n)
    assert n.startswith("m")  # lowercased, valid leading letter

    n, t = crew.worker_name_and_label("task-2", "99agent", "build")
    assert len(n) <= 32
    assert herdr_pattern.fullmatch(n)
    assert n[0].isalpha()  # prepended valid leading letter


def test_legacy_task_compatibility(env):
    crew, fake, repo = env
    import time
    legacy = {
        "id": "legacy-task",
        "agent": "kiro",
        "kind": "build",
        "task": "Legacy build",
        "repo": str(repo),
        "worktree": str(repo),
        "owns_worktree": False,
        "branch": "crew/legacy-task",
        "base": "HEAD",
        "report": str(repo / "report.md"),
        "name": "crew-legacy-task",
        "phase": "working",
        "created": time.time(),
        "prompted_at": time.time(),
        "prev": "working",
        "seq": 0,
        "notified": None,
        "tab_id": "w1:t99",
        "pane_id": "w1:p99",
    }
    crew.save(legacy)

    # Legacy tab label falls back to crew:legacy-task
    assert crew.task_tab(legacy) == "crew:legacy-task"

    # Status shows live Herdr status using stored name
    fake.edit(lambda s: s["agents"].update({"crew-legacy-task": {"name": "crew-legacy-task", "pane_id": "w1:p99", "agent_status": "blocked"}}))
    assert "crew-legacy-task" in fake.state["agents"]
    st = crew.status()
    assert "legacy-task" in st
    assert "blocked" in st

    # Watcher processes legacy task using stored name and notifies with legacy tab label
    crew.tick("w1:p0", crew.config())
    msgs = coordinator_messages(fake)
    assert any("legacy-task" in m and "tab crew:legacy-task" in m for m in msgs)

    # Send messages legacy worker via stored name
    crew.send("legacy-task", "follow-up instruction")
    assert fake.state["agents"]["crew-legacy-task"]["prompts"][-1] == "follow-up instruction"


def test_grouped_completions_delivered_in_one_bubble(env):
    crew, fake, repo = env
    t1 = crew.spawn("feat1", "kiro", str(repo), "build", "Task 1", review=False)
    t2 = crew.spawn("feat2", "agy", str(repo), "scout", "Task 2")

    # t1 finishes while t2 is still active
    write_report(t1)
    fake.finish("kiro-build-feat1")
    crew.tick("w1:p0", crew.config())
    # t1 completion is held in outbox for grouping because t2 is still active
    assert coordinator_messages(fake) == []

    # t2 finishes, leaving no more active workers
    write_report(t2)
    fake.finish("agy-research-feat2")
    crew.tick("w1:p0", crew.config())

    msgs = coordinator_messages(fake)
    assert len(msgs) == 1
    assert "[crew] Feat1: report ready.\n[crew] Feat2: report ready." in msgs[0]


def test_urgent_alert_delivered_promptly_and_flushes_pending_completion(env):
    crew, fake, repo = env
    t1 = crew.spawn("feat1", "kiro", str(repo), "build", "Task 1", review=False)
    t2 = crew.spawn("feat2", "agy", str(repo), "build", "Task 2", review=False)

    # t1 finishes
    write_report(t1)
    fake.finish("kiro-build-feat1")

    # t2 encounters a blocker (approval dialog)
    fake.edit(lambda s: s["agents"]["agy-build-feat2"].update(agent_status="blocked"))

    crew.tick("w1:p0", crew.config())
    msgs = coordinator_messages(fake)
    # Delivered promptly on this tick without grouping delay
    assert len(msgs) == 1
    assert "Feat1: report ready." in msgs[0]
    assert "waiting on an approval" in msgs[0]


def test_quiet_window_delivers_when_other_worker_remains_active(env):
    crew, fake, repo = env
    t1 = crew.spawn("t1", "kiro", str(repo), "build", "Task 1", review=False)
    t2 = crew.spawn("t2", "agy", str(repo), "build", "Task 2", review=False)

    # t1 finishes at t=1000.0 while t2 is still active
    write_report(t1)
    fake.finish("kiro-build-t1")
    crew.tick("w1:p0", crew.config(), now=1000.0)
    assert coordinator_messages(fake) == []

    # At t=1005.0 (< group_delay 10s), t1 is still held for potential grouping
    crew.tick("w1:p0", crew.config(), now=1005.0)
    assert coordinator_messages(fake) == []

    # At t=1011.0 (> group_delay 10s), quiet window elapsed; t1 is delivered even though t2 is still active
    crew.tick("w1:p0", crew.config(), now=1011.0)
    msgs = coordinator_messages(fake)
    assert len(msgs) == 1
    assert "T1: report ready." in msgs[0]


def test_bounded_delivery_forces_delivery_under_continuous_activity(env):
    crew, fake, repo = env
    # Spawn tasks (t5 remains active throughout to simulate an ongoing long build)
    t1 = crew.spawn("t1", "kiro", str(repo), "build", "Task 1", review=False)
    t2 = crew.spawn("t2", "agy", str(repo), "build", "Task 2", review=False)
    t3 = crew.spawn("t3", "agy", str(repo), "scout", "Task 3")
    t4 = crew.spawn("t4", "agy", str(repo), "scout", "Task 4")
    t5 = crew.spawn("t5", "agy", str(repo), "build", "Long task", review=False)

    # t1 finishes at t=1000.0
    write_report(t1)
    fake.finish("kiro-build-t1")
    crew.tick("w1:p0", crew.config(), now=1000.0)
    assert coordinator_messages(fake) == []

    # New arrivals keep arriving every 8s (less than the 10s quiet window)
    write_report(t2)
    fake.finish("agy-build-t2")
    crew.tick("w1:p0", crew.config(), now=1008.0)
    assert coordinator_messages(fake) == []

    write_report(t3)
    fake.finish("agy-research-t3")
    crew.tick("w1:p0", crew.config(), now=1016.0)
    assert coordinator_messages(fake) == []

    write_report(t4)
    fake.finish("agy-research-t4")
    crew.tick("w1:p0", crew.config(), now=1024.0)
    assert coordinator_messages(fake) == []

    # At t=1031.0 (> max_group_delay of 30s from t1 at 1000.0):
    # Delivery is forced even though t5 is still active, so new arrivals cannot postpone delivery indefinitely
    crew.tick("w1:p0", crew.config(), now=1031.0)
    msgs = coordinator_messages(fake)
    assert len(msgs) == 1
    assert "T1: report ready." in msgs[0]
    assert "T2: report ready." in msgs[0]
    assert "T3: report ready." in msgs[0]
    assert "T4: report ready." in msgs[0]


def test_busy_coordinator_retries_and_preserves_outbox(env):
    crew, fake, repo = env
    t1 = crew.spawn("s1", "agy", str(repo), "scout", "Task 1")
    write_report(t1)
    fake.finish("agy-research-s1")

    # Coordinator is working
    fake.edit(lambda s: s["agents"]["coordinator"].update(agent_status="working"))
    crew.tick("w1:p0", crew.config())
    assert coordinator_messages(fake) == []
    outbox = json.loads((crew.state_dir() / "outbox.json").read_text())
    assert len(outbox) == 1

    # Coordinator becomes idle -> delivery succeeds and outbox clears
    fake.edit(lambda s: s["agents"]["coordinator"].update(agent_status="idle"))
    crew.tick("w1:p0", crew.config())
    assert len(coordinator_messages(fake)) == 1
    assert json.loads((crew.state_dir() / "outbox.json").read_text()) == []


def test_accepted_notice_is_not_resent_after_event_log_failure(env, monkeypatch):
    crew, fake, _ = env
    crew.notify("One accepted notice")

    def unavailable(_item):
        raise OSError("event log unavailable")

    monkeypatch.setattr(crew, "record_event", unavailable)
    with pytest.raises(OSError, match="event log unavailable"):
        crew.deliver("w1:p0", [], crew.config())
    assert not crew.deliver("w1:p0", [], crew.config())
    assert coordinator_messages(fake) == ["[crew] One accepted notice"]


def test_legacy_plain_string_outbox_entries(env):
    crew, fake, repo = env
    outbox = crew.state_dir() / "outbox.json"
    outbox.write_text(json.dumps(["legacy plain alert 1", "legacy plain alert 2"]))

    crew.tick("w1:p0", crew.config())
    msgs = coordinator_messages(fake)
    assert len(msgs) == 1
    assert msgs[0] == "[crew] legacy plain alert 1\n[crew] legacy plain alert 2"
    assert json.loads(outbox.read_text()) == []


def test_reliable_metadata_for_multiple_tasks_and_rework(env):
    crew, fake, repo = env
    task = crew.spawn("auth-fix", "kiro", str(repo), "build", "Auth task")
    write_report(task)
    fake.finish("kiro-build-auth-fix")
    crew.tick("w1:p0", crew.config())

    # Reviewer finishes with changes-needed
    write_report(crew.load("auth-fix-r"), "Verdict: changes-needed\n")
    fake.finish("agy-review-auth-fix")
    crew.tick("w1:p0", crew.config())

    msgs = coordinator_messages(fake)
    assert len(msgs) == 1
    # Does not assert task success; states that review is ready for inspection
    assert "[crew] Auth fix: ready for review." in msgs[0]

    # Verify durable state record
    events = crew.delivered_events()
    assert len(events) == 1
    ev = events[0]
    assert ev["id"] == "auth-fix"
    assert ev["target_branch"] == "main"
    assert ev["repo"] == str(repo)
    assert ev["event"] == "ready"
    assert "Auth fix: ready for review." in ev["text"]

    # Verify status command reflects recent notices
    st = crew.status()
    assert "recent notices:" in st
    assert "auth-fix (ready):" in st

    # Rework round: send fix request to worker
    crew.send("auth-fix", "Address findings")
    write_report(crew.load("auth-fix"))
    fake.finish("kiro-build-auth-fix")
    crew.tick("w1:p0", crew.config())

    write_report(crew.load("auth-fix-r"), "Verdict: approve\n")
    fake.finish("agy-review-auth-fix")
    crew.tick("w1:p0", crew.config())

    # Second wake delivered and recorded without being suppressed
    events = crew.delivered_events()
    assert len(events) == 2
    assert events[1]["id"] == "auth-fix"
    assert events[1]["event"] == "ready"


def test_review_start_and_task_exception_diagnostics_retention(env, monkeypatch):
    crew, fake, repo = env
    task = crew.spawn("fail-rev", "kiro", str(repo), "build", "Test failure handling")
    write_report(task)
    fake.finish("kiro-build-fail-rev")

    # Inject an error during review spawn with a long command and absolute path
    long_error = "git worktree add -b crew/fail-rev-r /Users/test/very/long/path/app-fail-rev fatal: path already exists"
    def fail_spawn(*args, **kwargs):
        raise crew.CrewError(long_error)
    monkeypatch.setattr(crew, "spawn", fail_spawn)

    crew.tick("w1:p0", crew.config())
    msgs = coordinator_messages(fake)
    assert len(msgs) == 1
    # Visible text is short and actionable; excludes long commands and absolute paths
    assert msgs[0] == "[crew] Fail rev: review could not start."
    assert "/Users/test/very/long/path" not in msgs[0]

    # Full diagnostic is preserved in task state and report
    rep = crew.report("fail-rev")
    assert f"error: {long_error}" in rep

    # Full diagnostic is preserved in status
    st = crew.status()
    assert f"error (fail-rev): {long_error}" in st
    assert f"[error: {long_error}]" in st
    catch_up = crew.summary()
    assert "Needs attention (1):\n- fail-rev" in catch_up
    assert "review could not start" in catch_up

    # Full diagnostic is preserved in delivered events record
    events = crew.delivered_events()
    assert events[-1]["error"] == long_error
