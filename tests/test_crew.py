"""Tests run the real crew code against real temporary git repos and a fake `herdr`
binary whose agents are controlled through a JSON state file."""
from __future__ import annotations

import json
import os
from pathlib import Path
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
        if agent["name"] != "coordinator": agent["agent_status"] = "working"
        out({"type": "agent_prompted", "agent": agent})
    if cmd == ["agent", "list"]:
        out({"type": "agent_list", "agents": list(s["agents"].values())})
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
    for folder in ("config", "prompts"):
        for src in (ROOT / folder).iterdir():
            dest = crew_home / folder / src.name
            dest.parent.mkdir(exist_ok=True)
            shutil.copyfile(src, dest)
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


def write_report(task, text="Status: done\nSummary: ok\n"):
    Path(task["report"]).write_text(text)


def test_spawn_creates_branch_worktree_brief_and_starts_agent(env):
    crew, fake, repo = env
    task = crew.spawn("login-fix", "kiro", str(repo), "build", "Fix the login bug")
    wt = Path(task["worktree"])
    assert wt.is_dir() and task["branch"] == "crew/login-fix"
    assert "crew/login-fix" in subprocess.run(["git", "-C", str(repo), "branch"], capture_output=True, text=True).stdout
    brief = (wt / ".crew" / "login-fix.brief.md").read_text()
    assert "Fix the login bug" in brief and "{{" not in brief
    assert "/.crew/" in (repo / ".git" / "info" / "exclude").read_text()
    agent = fake.state["agents"]["crew-login-fix"]
    assert agent["argv"] == ["chat", "--model", "claude-opus-5.5", "--trust-all-tools"]
    assert "login-fix.brief.md" in agent["prompts"][0]
    assert crew.load("login-fix")["phase"] == "working"
    assert subprocess.run(["git", "-C", str(wt), "status", "--porcelain"], capture_output=True, text=True).stdout == ""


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
    fake.finish("crew-feat")
    crew.tick("w1:p0", crew.config())
    builder = crew.load("feat")
    assert builder["phase"] == "reviewing" and builder["reviewer"] == "feat-r"
    reviewer = crew.load("feat-r")
    assert reviewer["worktree"] == builder["worktree"] and not reviewer["owns_worktree"]
    assert fake.state["agents"]["crew-feat-r"]["argv"][:2] == ["--model", "gemini-3.8-flash-high"]
    assert coordinator_messages(fake) == []     # Codex is not woken between build and review
    write_report(reviewer, "Verdict: approve\n")
    fake.finish("crew-feat-r")
    crew.tick("w1:p0", crew.config())
    msgs = coordinator_messages(fake)
    assert len(msgs) == 1 and "feat built by kiro and reviewed by agy" in msgs[0] and msgs[0].startswith("[crew]")
    assert crew.load("feat")["phase"] == "reviewed"
    crew.tick("w1:p0", crew.config())
    assert len(coordinator_messages(fake)) == 1  # no duplicate wakes


def test_fix_round_reprompts_existing_reviewer(env):
    crew, fake, repo = env
    task = crew.spawn("feat", "kiro", str(repo), "build", "Add a feature")
    write_report(task); fake.finish("crew-feat"); crew.tick("w1:p0", crew.config())
    write_report(crew.load("feat-r"), "Verdict: changes-needed\n"); fake.finish("crew-feat-r"); crew.tick("w1:p0", crew.config())
    crew.send("feat", "Fix finding 1")
    assert fake.state["agents"]["crew-feat"]["prompts"][-1] == "Fix finding 1"
    write_report(crew.load("feat")); fake.finish("crew-feat"); crew.tick("w1:p0", crew.config())
    prompts = fake.state["agents"]["crew-feat-r"]["prompts"]
    assert len(prompts) == 2 and "Re-review" in prompts[-1]
    assert len(fake.calls("agent", "start")) == 2  # no third agent


def test_scout_finish_wakes_coordinator_directly(env):
    crew, fake, repo = env
    task = crew.spawn("map-auth", "agy", str(repo), "scout", "Map the auth flow")
    write_report(task); fake.finish("crew-map-auth"); crew.tick("w1:p0", crew.config())
    assert crew.load("map-auth")["phase"] == "reported"
    assert "map-auth (agy scout, " in coordinator_messages(fake)[0]
    assert f"{crew.project_label(task['repo'])} -> main) finished" in coordinator_messages(fake)[0]
    assert not crew.task_file("map-auth-r").exists()


def test_stop_without_report_and_blocked_are_reported_once(env):
    crew, fake, repo = env
    crew.spawn("q", "agy", str(repo), "build", "Do it")
    fake.edit(lambda s: s["agents"]["crew-q"].update(agent_status="blocked"))
    crew.tick("w1:p0", crew.config()); crew.tick("w1:p0", crew.config())
    msgs = coordinator_messages(fake)
    assert len(msgs) == 1 and "waiting on an approval" in msgs[0]
    fake.finish("crew-q"); crew.tick("w1:p0", crew.config())
    msgs = coordinator_messages(fake)
    assert len(msgs) == 2 and "without writing its report" in msgs[1]
    assert crew.load("q")["phase"] == "no-report"


def test_wake_waits_while_coordinator_is_busy(env):
    crew, fake, repo = env
    task = crew.spawn("s", "agy", str(repo), "scout", "Look")
    fake.edit(lambda s: s["agents"]["coordinator"].update(agent_status="working"))
    write_report(task); fake.finish("crew-s"); crew.tick("w1:p0", crew.config())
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
    fake.edit(lambda s: s["agents"]["crew-trust"].update(agent_status="idle"))
    crew.tick("w1:p0", crew.config())
    assert "trust.brief.md" in fake.state["agents"]["crew-trust"]["prompts"][0]
    assert crew.load("trust")["phase"] == "working"


def test_idle_right_after_prompt_is_not_mistaken_for_finished(env):
    crew, fake, repo = env
    crew.spawn("slow", "agy", str(repo), "build", "Do it", review=False)
    fake.edit(lambda s: s["agents"]["crew-slow"].update(agent_status="idle"))  # turn not started yet
    crew.tick("w1:p0", crew.config())
    assert crew.load("slow")["phase"] == "working" and coordinator_messages(fake) == []
    fake.edit(lambda s: s["agents"]["crew-slow"].update(agent_status="working"))
    crew.tick("w1:p0", crew.config())
    fake.finish("crew-slow")
    crew.tick("w1:p0", crew.config())
    assert "without writing its report" in coordinator_messages(fake)[0]


def test_prompt_that_never_starts_is_reported(env):
    crew, fake, repo = env
    task = crew.spawn("stuck", "agy", str(repo), "build", "Do it", review=False)
    fake.edit(lambda s: s["agents"]["crew-stuck"].update(agent_status="idle"))
    task = crew.load("stuck"); task["prompted_at"] -= 600; crew.save(task)
    crew.tick("w1:p0", crew.config())
    assert crew.load("stuck")["phase"] == "no-report"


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
