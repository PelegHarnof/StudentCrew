from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess

from .errors import HerdrContextError, TransportError


KINDS = {"coordinator": "codex", "builder": "kiro", "scout": "agy", "reviewer": "agy"}
DEFAULT_ARGUMENTS = {
    "coordinator": ["--no-daemon"],
    "builder": ["--model", "claude-opus-5.5"],
    "scout": ["--model", "gemini-3.8-flash-high", "--effort", "high", "--mode", "plan", "--sandbox"],
    "reviewer": ["--model", "gemini-3.8-flash-high", "--effort", "high", "--mode", "plan", "--sandbox"],
}


class Herdr:
    """CLI transport. All live calls require the inherited managed-pane context."""
    def __init__(self, *, executable="herdr", env=None, runner=None):
        self.executable = executable
        self.env = os.environ.copy() if env is None else dict(env)
        self.runner = runner or subprocess.run

    def require_context(self):
        if self.env.get("HERDR_ENV") != "1" or not self.env.get("HERDR_PANE_ID"):
            raise HerdrContextError(
                "Run Codex/crew inside a Herdr-managed pane (HERDR_ENV=1 with HERDR_PANE_ID). "
                "StudentCrew will not inspect or control a focused session from outside Herdr."
            )

    def call(self, parts, *, timeout_s=30):
        self.require_context()
        try:
            response = self.runner(
                [self.executable, *parts], capture_output=True, text=True,
                timeout=timeout_s, env=self.env,
            )
        except subprocess.TimeoutExpired as error:
            raise TransportError("Herdr call timed out; inspect before resubmitting", code="timeout", ambiguous=True) from error
        except OSError as error:
            raise TransportError(f"Cannot execute Herdr: {error.strerror}") from error
        text = response.stdout if response.returncode == 0 else response.stderr
        try:
            payload = json.loads(text)
        except ValueError as error:
            raise TransportError("Herdr returned malformed output; no retry was sent", ambiguous=True) from error
        if not isinstance(payload, dict):
            raise TransportError("Herdr response must be a JSON object", ambiguous=True)
        if response.returncode or payload.get("error"):
            error = payload.get("error") or {}
            if not isinstance(error, dict):
                error = {"message": str(error)}
            code = error.get("code", "transport_error")
            raise TransportError(error.get("message", "Herdr request failed"), code=code,
                                 ambiguous=code not in ("agent_blocked", "agent_not_found", "invalid_params"))
        if not isinstance(payload.get("result"), dict):
            raise TransportError("Herdr response is missing its result", ambiguous=True)
        return payload["result"]

    def get(self, target):
        result = self.call(["agent", "get", target])
        if not isinstance(result.get("agent"), dict):
            raise TransportError("Herdr response is missing the agent")
        return result["agent"]

    def start(self, role, pane, name, *, model=None, run_dir=None):
        if role not in KINDS or not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", name):
            raise TransportError("Invalid role or agent name")
        if not isinstance(pane, str) or not pane or pane.startswith("-"):
            raise TransportError("Use an explicit pane ID returned by Herdr")
        arguments = list(DEFAULT_ARGUMENTS[role])
        if model:
            if role in ("scout", "reviewer") and model != "gemini-3.8-flash-high":
                raise TransportError("Google workers are pinned to Gemini 3.8 Flash High")
            if "--model" in arguments:
                arguments[arguments.index("--model") + 1] = model
            else:
                arguments += ["--model", model]
        if role == "coordinator" and run_dir:
            arguments += ["--add-dir", str(Path(run_dir).resolve())]
        return self.call(["agent", "start", name, "--kind", KINDS[role], "--pane", pane,
                          "--timeout", "30000", "--", *arguments], timeout_s=35)

    def split(self, *, direction, cwd):
        if direction not in ("right", "down") or not Path(cwd).is_absolute():
            raise TransportError("Choose right/down and an absolute working directory")
        return self.call(["pane", "split", "--current", "--direction", direction,
                          "--cwd", str(cwd), "--no-focus"])

    def prompt(self, target, text, *, timeout_ms=30000):
        if not 1 <= timeout_ms <= 21600000:
            raise TransportError("Invalid prompt timeout")
        return self.call(["agent", "prompt", target, text, "--wait", "--timeout", str(timeout_ms)],
                         timeout_s=timeout_ms / 1000 + 5)

    def read(self, target, *, lines=200):
        result = self.call(["agent", "read", target, "--source", "recent-unwrapped", "--lines", str(lines)])
        if not isinstance(result.get("read"), dict) or not isinstance(result["read"].get("text"), str):
            raise TransportError("Herdr read response is missing text")
        return result["read"]


def identity(agent):
    return {key: agent.get(key) for key in ("terminal_id", "agent", "agent_session", "name")}


def same_occupant(expected, agent):
    observed = identity(agent)
    if any(expected.get(key) != observed.get(key) for key in ("terminal_id", "agent", "name")):
        return False
    # Session metadata is optional and may first appear after the first turn.
    return expected.get("agent_session") is None or expected["agent_session"] == observed.get("agent_session")


def validate_agent(agent, role, worktree, *, ready=False):
    if agent.get("agent") != KINDS[role]:
        raise TransportError(f"Expected {KINDS[role]} for {role}")
    cwd = agent.get("foreground_cwd") or agent.get("cwd")
    if not cwd or Path(cwd).resolve() != Path(worktree).resolve():
        raise TransportError("Agent working directory differs from this run's isolated working copy")
    if ready and (agent.get("agent_status") not in ("idle", "done") or not agent.get("interactive_ready", False)):
        raise TransportError("Agent is working, blocked, or not ready; no prompt was submitted", code="agent_not_ready")
