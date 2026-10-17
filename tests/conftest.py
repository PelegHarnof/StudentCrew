import json
from pathlib import Path
import subprocess

import pytest

from student_crew.herdr import KINDS
from student_crew.repository import prepare


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "application"
    path.mkdir()
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    subprocess.run(["git", "-C", str(path), "config", "user.email", "fixture@example.invalid"], check=True)
    subprocess.run(["git", "-C", str(path), "config", "user.name", "Synthetic test fixture"], check=True)
    (path / "app.py").write_text("value = 1\n")
    (path / ".gitignore").write_text("__pycache__/\n*.pyc\n")
    subprocess.run(["git", "-C", str(path), "add", "."], check=True)
    subprocess.run(["git", "-C", str(path), "commit", "-qm", "fixture baseline"], check=True)
    return path


@pytest.fixture
def task():
    import sys
    return {"prompt": "Synthetic fixture task: change value to two", "checks": [
        {"name": "value", "argv": [sys.executable, "-c", "assert __import__('app').value == 2"], "timeout_s": 5}
    ]}


@pytest.fixture
def run(repo, task):
    return prepare(repo, task, mode="crew")


class FakeHerdr:
    """Synthetic transport; never invokes Herdr, a provider, or a network."""
    def __init__(self, worktree):
        self.agents = {}
        self.prompts = []
        self.worktree = worktree
        self.behavior = None
        self.read_text = "Synthetic review: no reproducible defect in this fixture"

    def require_context(self):
        pass

    def add(self, role, target="w-fixture:p-fixture", *, status="idle"):
        self.agents[target] = {
            "agent": KINDS[role], "pane_id": target, "terminal_id": "terminal-" + target,
            "name": "fixture-" + role, "agent_status": status, "interactive_ready": True,
            "cwd": self.worktree,
            "agent_session": {"agent": KINDS[role], "kind": "id", "source": "fixture", "value": "session-" + target},
        }
        return target

    def get(self, target):
        return dict(self.agents[target])

    def prompt(self, target, text, *, timeout_ms):
        self.prompts.append((target, text))
        if self.behavior:
            self.behavior(target, text)
        return {"type": "agent_prompted", "agent": dict(self.agents[target])}

    def read(self, target):
        return {"text": self.read_text, "truncated": False, "pane_id": target}


@pytest.fixture
def fake(run):
    return FakeHerdr(run.load()["worktree"])
