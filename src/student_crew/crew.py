"""StudentCrew: a slim Herdr crew.

Codex coordinates from its own Herdr pane. Workers (Kiro, AGY) run in their own
Herdr tabs and git worktrees. A free watcher process polls Herdr and messages
Codex only when something happened, so the coordinator never polls.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

from . import __version__

ROOT = Path(__file__).resolve().parents[2]
ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,23}")
KINDS = ("build", "scout", "review", "test")
ACTIVE = ("starting", "working", "blocked", "no-report")


class CrewError(Exception):
    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


# ---------------------------------------------------------------- paths/config

def home() -> Path:
    return Path(os.environ.get("CREW_HOME", ROOT))


def state_dir() -> Path:
    path = home() / "state"
    (path / "tasks").mkdir(parents=True, exist_ok=True)
    return path


def worktrees_dir() -> Path:
    return Path(os.environ.get("CREW_WORKTREES", Path.home() / ".studentcrew" / "worktrees"))


def config() -> dict:
    base = json.loads((home() / "config" / "agents.json").read_text())
    local = home() / "config" / "agents.local.json"
    if local.is_file():
        extra = json.loads(local.read_text())
        base["agents"] = {**base.get("agents", {}), **extra.pop("agents", {})}
        base.update(extra)
    return base


def write_json(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    tmp.replace(path)


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default


# ---------------------------------------------------------------- agy trust

DEFAULT_AGY_SETTINGS = Path.home() / ".gemini" / "antigravity-cli" / "settings.json"


def agy_settings_path() -> Path:
    custom = os.environ.get("AGY_SETTINGS_PATH")
    if custom:
        return Path(custom)
    return DEFAULT_AGY_SETTINGS


def _prepare_secure_file(target: Path, content: str, target_mode: int | None = None) -> Path:
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise CrewError(f"Failed creating directory {target.parent}: {error}")
    fd = None
    tmp_path = None
    try:
        fd, tmp_str = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
        tmp_path = Path(tmp_str)
        if target_mode is not None:
            try:
                os.fchmod(fd, target_mode)
            except OSError as error:
                raise CrewError(f"Failed to set permissions on temporary file for {target}: {error}")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                fd = None  # fdopen takes ownership of closing fd
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as error:
            raise CrewError(f"Failed writing temporary file for {target}: {error}")
        return tmp_path
    except Exception:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise


def trust_agy_worktree(worktree: Path | str, *, settings_path: Path | str | None = None,
                       backup_dir: Path | str | None = None) -> bool:
    """Register a Crew-owned worktree path in AGY's trustedWorkspaces setting.

    Returns True if a new entry was added, or False if already trusted.
    Preserves all existing settings and permissions, creates a timestamped private
    backup before any change under ignored Crew state, writes atomically, and
    serializes Crew writers using an exclusive lockfile.
    """
    canonical = str(Path(worktree).resolve())
    if not canonical.strip():
        raise CrewError("Worktree path cannot be empty.")

    target_path = Path(settings_path) if settings_path is not None else agy_settings_path()
    try:
        target_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise CrewError(f"Failed creating directory for AGY settings at {target_path.parent}: {error}")

    lock_path = target_path.parent / f"{target_path.name}.lock"
    try:
        lock_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    except OSError as error:
        raise CrewError(f"Failed opening lockfile for {target_path}: {error}")

    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        try:
            initial_bytes = None
            raw_str = None
            if target_path.is_file():
                try:
                    initial_bytes = target_path.read_bytes()
                    raw_str = initial_bytes.decode("utf-8")
                except OSError as error:
                    raise CrewError(f"Cannot read AGY settings at {target_path}: {error}")
                except UnicodeDecodeError as error:
                    raise CrewError(f"Failed decoding AGY settings at {target_path}: {error}; file was preserved.")
                try:
                    data = json.loads(raw_str)
                except (json.JSONDecodeError, ValueError) as error:
                    raise CrewError(f"Failed to parse AGY settings at {target_path}: {error}; file was preserved.")
                if not isinstance(data, dict):
                    raise CrewError(f"AGY settings at {target_path} is not a JSON object ({type(data).__name__}); file was preserved.")
                if "trustedWorkspaces" in data:
                    if not isinstance(data["trustedWorkspaces"], list):
                        raise CrewError(f"trustedWorkspaces in AGY settings at {target_path} is not a list; file was preserved.")
                    if any(not isinstance(item, str) for item in data["trustedWorkspaces"]):
                        raise CrewError(f"trustedWorkspaces in AGY settings at {target_path} contains non-string entries; file was preserved.")
                    trusted = data["trustedWorkspaces"]
                else:
                    trusted = []
                    data["trustedWorkspaces"] = trusted
            else:
                trusted = []
                data = {"trustedWorkspaces": trusted}

            if canonical in trusted:
                return False

            if raw_str is not None:
                b_dir = Path(backup_dir) if backup_dir is not None else (state_dir() / "private" / "agy-trust-backups")
                try:
                    b_dir.mkdir(parents=True, exist_ok=True)
                except OSError as error:
                    raise CrewError(f"Failed creating backup directory at {b_dir}: {error}")
                ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
                backup_file = b_dir / f"{ts}Z-settings.json"
                backup_tmp = _prepare_secure_file(backup_file, raw_str, target_mode=0o600)
                try:
                    backup_tmp.replace(backup_file)
                except OSError as error:
                    raise CrewError(f"Failed to create backup at {backup_file}: {error}")
                finally:
                    backup_tmp.unlink(missing_ok=True)

            trusted.append(canonical)

            if target_path.exists():
                try:
                    mode = target_path.stat().st_mode & 0o777
                except OSError as error:
                    raise CrewError(f"Failed to read permissions on {target_path}: {error}")
            else:
                mode = 0o600

            content = json.dumps(data, indent=2) + "\n"
            settings_tmp = _prepare_secure_file(target_path, content, target_mode=mode)
            try:
                # Re-verify target file state immediately before atomic replacement
                if initial_bytes is None:
                    if target_path.exists():
                        raise CrewError(f"AGY settings at {target_path} was created by an external process during registration; aborting update to prevent lost updates.")
                else:
                    if not target_path.is_file():
                        raise CrewError(f"AGY settings at {target_path} was removed by an external process during registration; aborting update to prevent lost updates.")
                    try:
                        current_bytes = target_path.read_bytes()
                    except OSError as error:
                        raise CrewError(f"Failed to verify AGY settings at {target_path}: {error}")
                    if current_bytes != initial_bytes:
                        raise CrewError(f"AGY settings at {target_path} was modified by an external process during registration; aborting update to prevent lost updates.")
                try:
                    settings_tmp.replace(target_path)
                except OSError as error:
                    raise CrewError(f"Failed replacing AGY settings at {target_path}: {error}")
            finally:
                settings_tmp.unlink(missing_ok=True)

            return True
        finally:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
    finally:
        os.close(lock_fd)


# ---------------------------------------------------------------- tasks

def task_file(tid: str) -> Path:
    return state_dir() / "tasks" / f"{tid}.json"


def load(tid: str) -> dict:
    data = read_json(task_file(tid), None)
    if data is None:
        raise CrewError(f"No task named {tid}. See `crew status`.")
    return data


def save(task: dict) -> None:
    write_json(task_file(task["id"]), task)


def all_tasks() -> list[dict]:
    rows = [read_json(p, None) for p in (state_dir() / "tasks").glob("*.json")]
    return sorted((r for r in rows if r), key=lambda r: r["created"])


# ---------------------------------------------------------------- herdr / git

def in_herdr() -> bool:
    return os.environ.get("HERDR_ENV") == "1" and bool(os.environ.get("HERDR_PANE_ID"))


def require_herdr() -> None:
    if not in_herdr():
        raise CrewError("Run this inside a Herdr pane (HERDR_ENV=1 and HERDR_PANE_ID must be inherited).")


def herdr(*args: str, timeout: float = 60) -> dict:
    cmd = [os.environ.get("CREW_HERDR", "herdr"), *args]
    label = " ".join(args[:2])
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as error:
        raise CrewError("herdr is not installed or not on PATH") from error
    except subprocess.TimeoutExpired as error:
        raise CrewError(f"herdr {label} timed out; inspect before retrying", "timeout") from error
    text = proc.stdout if proc.returncode == 0 else (proc.stderr or proc.stdout)
    try:
        data = json.loads(text) if text.strip() else {}
    except ValueError as error:
        raise CrewError(f"herdr {label}: {text.strip()[:300]}") from error
    if proc.returncode or (isinstance(data, dict) and data.get("error")):
        err = data.get("error") if isinstance(data, dict) else None
        err = err if isinstance(err, dict) else {"message": str(err or text.strip())}
        raise CrewError(f"herdr {label} failed: {err.get('message', '')}", err.get("code"))
    return data.get("result", data) if isinstance(data, dict) else {}


def git(repo, *args: str, check: bool = True) -> str:
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if check and proc.returncode:
        raise CrewError(f"git {args[0]}: {proc.stderr.strip()}")
    return proc.stdout.strip()


def exclude_crew_dir(repo: Path) -> None:
    """Keep worker briefs/reports out of git via the repo's local exclude file."""
    common = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    exclude = common / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    lines = exclude.read_text().splitlines() if exclude.is_file() else []
    if "/.crew/" not in lines:
        with exclude.open("a") as handle:
            handle.write(("" if not lines or lines[-1] == "" else "\n") + "/.crew/\n")


def close_tab(tab_id) -> None:
    if not tab_id:
        return
    try:
        herdr("tab", "close", tab_id)
    except CrewError:
        pass  # already closed by the user


# ---------------------------------------------------------------- briefs

def render(kind: str, values: dict) -> str:
    text = (home() / "prompts" / f"{kind}.md").read_text()
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", str(value))
    return text


def kickoff(task: dict) -> str:
    return (f"You are a StudentCrew {task['kind']} worker. Read your brief at .crew/{task['id']}.brief.md "
            f"and follow it exactly. Write .crew/{task['id']}.report.md as your very last step.")


# ---------------------------------------------------------------- commands

def spawn(tid, agent, repo, kind, text, *, base="HEAD", review=None, parent=None, autowatch=True):
    require_herdr()
    cfg = config()
    if not ID_RE.fullmatch(tid):
        raise CrewError("Task id: lowercase letters, digits, dashes; max 24 chars (e.g. login-fix).")
    if agent not in cfg["agents"]:
        raise CrewError(f"Unknown agent {agent!r}. Known: {', '.join(cfg['agents'])}")
    if kind not in KINDS:
        raise CrewError(f"Kind must be one of {', '.join(KINDS)}")
    if task_file(tid).exists():
        raise CrewError(f"Task {tid} already exists; pick another id or `crew done {tid}` first.")
    if not text.strip():
        raise CrewError("The task description is empty.")

    if parent:  # a reviewer shares the builder's worktree read-only
        repo, worktree, branch, base_sha = (Path(parent["repo"]), Path(parent["worktree"]),
                                            parent["branch"], parent["base"])
        owns_worktree = False
    else:
        repo = Path(git(repo, "rev-parse", "--show-toplevel"))
        base_sha = git(repo, "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}")
        branch = f"crew/{tid}"
        worktree = worktrees_dir() / f"{repo.name}-{tid}"
        worktree.parent.mkdir(parents=True, exist_ok=True)
        git(repo, "worktree", "add", "-b", branch, str(worktree), base_sha)
        owns_worktree = True
    exclude_crew_dir(repo)
    crew_dir = worktree / ".crew"
    crew_dir.mkdir(exist_ok=True)
    report = crew_dir / f"{tid}.report.md"
    values = {"ID": tid, "KIND": kind, "TASK": text.strip(), "WORKTREE": worktree, "BRANCH": branch,
              "BASE": base_sha, "REPORT": report, "EVIDENCE": crew_dir / f"{tid}-evidence",
              "PARENT_ID": parent["id"] if parent else "", "PARENT_REPORT": parent["report"] if parent else ""}
    (crew_dir / f"{tid}.brief.md").write_text(render(kind, values))

    if review is None:
        review = kind == "build" and cfg.get("review_builds", True)
    task = {"id": tid, "agent": agent, "kind": kind, "task": text.strip(), "repo": str(repo),
            "worktree": str(worktree), "owns_worktree": owns_worktree, "branch": branch, "base": base_sha,
            "report": str(report), "name": f"crew-{tid}", "review": bool(review),
            "parent": parent["id"] if parent else None, "reviewer": None, "phase": "starting",
            "created": time.time(), "prompted_at": None, "prev": None, "seq": None, "notified": None}
    tab = herdr("tab", "create", "--cwd", str(worktree), "--label", f"crew:{tid}", "--no-focus")
    task["tab_id"] = tab["tab"]["tab_id"]
    task["pane_id"] = tab["root_pane"]["pane_id"]
    save(task)

    profile = cfg["agents"][agent]
    try:
        if profile.get("kind") == "agy" and cfg.get("trust_agy_worktrees", True):
            try:
                trust_agy_worktree(worktree)
            except OSError as error:
                raise CrewError(f"Failed to register AGY trust for {worktree}: {error}")
        started = herdr("agent", "start", task["name"], "--kind", profile["kind"], "--pane", task["pane_id"],
                        "--timeout", str(profile.get("start_timeout_ms", 60000)), "--", *profile.get("args", []),
                        timeout=profile.get("start_timeout_ms", 60000) / 1000 + 10)
    except CrewError as error:
        task["phase"] = "blocked" if error.code == "agent_not_ready" else "failed"
        task["error"] = str(error)
        save(task)
        if task["phase"] == "failed":
            raise
        if autowatch:
            ensure_watcher()
        return task  # startup dialog (trust/sign-in); the watcher will report it
    task["seq"] = (started.get("agent") or {}).get("completion_seq")
    prompt(task, kickoff(task))
    if autowatch:
        ensure_watcher()
    return task


def prompt(task: dict, text: str) -> None:
    herdr("agent", "prompt", task["name"], text)
    # "prompted" is not "working": the agent may still look idle for a moment after submission.
    task.update(phase="working", prompted_at=time.time(), prev="prompted", notified=None)
    save(task)


def send(tid: str, text: str) -> dict:
    require_herdr()
    task = load(tid)
    if task["phase"] == "closed":
        raise CrewError(f"{tid} is closed.")
    prompt(task, text)
    return task


def report(tid: str) -> str:
    task = load(tid)
    out = [f"# {tid} · {task['agent']} · {task['kind']} · {task['phase']}"]
    out.append(_read_or(task["report"], "(no report yet)"))
    if task.get("reviewer"):
        reviewer = load(task["reviewer"])
        out += [f"\n# review {reviewer['id']} · {reviewer['agent']} · {reviewer['phase']}",
                _read_or(reviewer["report"], "(no review yet)")]
    if task["kind"] == "build" and Path(task["worktree"]).is_dir():
        stat = git(task["worktree"], "diff", "--stat", f"{task['base']}..HEAD", check=False)
        dirty = git(task["worktree"], "status", "--porcelain", check=False)
        out += ["\n# diff vs base", stat or "(no commits)"]
        if dirty:
            out.append(f"uncommitted: {len(dirty.splitlines())} file(s)")
        out.append(f"full diff: git -C {shlex.quote(task['worktree'])} diff {task['base'][:12]}..HEAD")
    return "\n".join(out)


def _read_or(path, fallback: str) -> str:
    try:
        return Path(path).read_text().strip() or fallback
    except FileNotFoundError:
        return fallback


def done(tid: str, *, force=False, delete_branch=False) -> str:
    task = load(tid)
    reviewers = [t for t in all_tasks() if t.get("parent") == tid]
    if task["owns_worktree"] and Path(task["worktree"]).is_dir():
        dirty = git(task["worktree"], "status", "--porcelain")
        if dirty and not force:
            raise CrewError(f"{tid} has uncommitted changes in {task['worktree']}. Commit them, or use --force to discard.")
    for row in [task, *reviewers]:
        close_tab(row.get("tab_id"))
        row["phase"] = "closed"
        save(row)
    if task["owns_worktree"] and Path(task["worktree"]).is_dir():
        git(task["repo"], "worktree", "remove", *(["--force"] if force else []), task["worktree"])
    if not task["owns_worktree"]:
        return f"{tid} closed."
    unused = git(task["repo"], "rev-list", "--count", f"{task['base']}..{task['branch']}", check=False) == "0"
    if delete_branch or unused:
        git(task["repo"], "branch", "-D" if force or unused else "-d", task["branch"])
        return f"{tid} closed; branch {task['branch']} deleted{' (it had no commits)' if unused else ''}."
    return (f"{tid} closed; branch {task['branch']} kept.\n"
            f"merge: git -C {shlex.quote(task['repo'])} merge {task['branch']}")


def status() -> str:
    live = {}
    if in_herdr():
        try:
            live = {a.get("name"): a.get("agent_status") for a in herdr("agent", "list").get("agents", [])}
        except CrewError:
            pass
    rows = [t for t in all_tasks() if t["phase"] != "closed"]
    lines = [f"watcher: {'running' if watcher_pid() else 'not running'}"]
    if not rows:
        return "\n".join(lines + ["no open tasks"])
    lines.append(f"{'ID':<26}{'AGENT':<8}{'KIND':<8}{'PHASE':<11}{'HERDR':<9}AGE")
    for t in rows:
        age = int((time.time() - t["created"]) / 60)
        lines.append(f"{t['id']:<26}{t['agent']:<8}{t['kind']:<8}{t['phase']:<11}{live.get(t['name'], '-'):<9}{age}m")
    return "\n".join(lines)


def doctor() -> str:
    lines = [f"studentcrew {__version__}"]
    for name in ("herdr", "codex", "kiro-cli", "agy", "git"):
        path = shutil.which(name)
        version = "missing"
        if path:
            try:
                proc = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=10)
                version = (proc.stdout or proc.stderr).strip().splitlines()[0] if (proc.stdout or proc.stderr).strip() else "?"
            except (OSError, subprocess.TimeoutExpired, IndexError):
                version = "?"
        lines.append(f"{name:<9}{version}")
    lines.append(f"herdr pane: {'yes' if in_herdr() else 'no (run inside Herdr)'}")
    try:
        cfg = config()
        lines.append(f"agents: {', '.join(cfg['agents'])}; reviewer: {cfg.get('reviewer')}; wake: {cfg.get('wake', {}).get('mode')}; agy trust: {'auto' if cfg.get('trust_agy_worktrees', True) else 'off'}")
    except (OSError, ValueError, KeyError) as error:
        lines.append(f"config error: {error}")
    lines.append(f"watcher: {'running' if watcher_pid() else 'not running'}")
    return "\n".join(lines)


# ---------------------------------------------------------------- watcher

def watcher_pid():
    pid = read_json(state_dir() / "watch.json", {}).get("pid")
    if not pid:
        return None
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, PermissionError):
        return None
    return pid


def ensure_watcher() -> None:
    """Start the watcher in its own Herdr tab, targeting the calling (coordinator) pane."""
    if watcher_pid() or os.environ.get("CREW_NO_AUTOWATCH") == "1":
        return
    tab = herdr("tab", "create", "--cwd", str(home()), "--label", "crew:watch", "--no-focus")
    command = shlex.join([sys.executable, str(ROOT / "bin" / "crew"), "watch",
                          "--coordinator", os.environ["HERDR_PANE_ID"]])
    herdr("pane", "run", tab["root_pane"]["pane_id"], command)


def notify(text: str) -> None:
    path = state_dir() / "outbox.json"
    pending = read_json(path, [])
    pending.append(text)
    write_json(path, pending)


def deliver(coordinator: str, agents: list[dict], cfg: dict) -> bool:
    path = state_dir() / "outbox.json"
    pending = read_json(path, [])
    if not pending:
        return False
    wake = cfg.get("wake", {})
    message = "\n".join(f"[crew] {line}" for line in pending)
    mode = wake.get("mode", "herdr")
    if mode == "codex-queue":
        if not wake.get("codex_thread"):
            raise CrewError("wake.mode is codex-queue but wake.codex_thread is not set")
        proc = subprocess.run(["codex", "queue", "--thread", wake["codex_thread"], "--message", message],
                              capture_output=True, text=True, timeout=60)
        if proc.returncode:
            raise CrewError(f"codex queue failed: {proc.stderr.strip()[:300]}")
    elif mode == "herdr":
        me = next((a for a in agents if coordinator in (a.get("pane_id"), a.get("name"))), None)
        if me and me.get("agent_status") in ("working", "blocked"):
            return False  # hold until the coordinator is free; never type into a busy turn
        herdr("agent", "prompt", coordinator, message)
    if wake.get("desktop_notification", True):
        try:
            herdr("notification", "show", "StudentCrew", "--body", pending[-1][:200], "--sound", "done")
        except CrewError:
            pass
    write_json(path, [])
    print(f"{time.strftime('%H:%M:%S')} woke coordinator:\n{message}", flush=True)
    return True


def finished(task: dict) -> None:
    fresh = False
    try:
        fresh = Path(task["report"]).stat().st_mtime >= (task.get("prompted_at") or 0) - 1
    except FileNotFoundError:
        pass
    if not fresh:
        task["phase"] = "no-report"
        notify(f"{task['id']} ({task['agent']}) stopped without writing its report; it may be asking a "
               f"question. Look at tab crew:{task['id']} or reply with `crew send {task['id']} \"...\"`.")
        return
    task["phase"] = "reported"
    if task["kind"] == "build" and task["review"]:
        reviewer = load(task["reviewer"]) if task.get("reviewer") else None
        try:
            if reviewer and reviewer["phase"] != "closed":
                prompt(reviewer, f"The builder updated the change (see .crew/{task['id']}.report.md). "
                                 f"Re-review it against your brief and overwrite your report.")
            else:
                rid = f"{task['id'][:21]}-r"
                rid = rid if not task_file(rid).exists() else f"{task['id'][:19]}-r{int(time.time()) % 100}"
                reviewer = spawn(rid, config().get("reviewer", "agy"), task["repo"], "review",
                                 task["task"], parent=task, autowatch=False)
                task["reviewer"] = reviewer["id"]
            task["phase"] = "reviewing"
        except CrewError as error:
            notify(f"{task['id']} finished but its review could not start: {error}. `crew report {task['id']}`")
        return
    if task.get("parent"):
        parent = load(task["parent"])
        parent["phase"] = "reviewed"
        save(parent)
        notify(f"{parent['id']} built by {parent['agent']} and reviewed by {task['agent']}. Run `crew report {parent['id']}`.")
    else:
        notify(f"{task['id']} ({task['agent']} {task['kind']}) finished. Run `crew report {task['id']}`.")


def tick(coordinator: str, cfg: dict) -> None:
    agents = herdr("agent", "list").get("agents", [])
    by_name = {a.get("name"): a for a in agents if a.get("name")}
    stale_after = cfg.get("stale_minutes", 90) * 60
    for tid in [t["id"] for t in all_tasks()]:
        task = load(tid)  # reload: handling one task can update another (builder <-> reviewer)
        if task["phase"] not in ACTIVE:
            continue
        info = by_name.get(task["name"])
        if info is None:
            if task["phase"] != "starting":
                task["phase"] = "exited"
                notify(f"{task['id']} ({task['agent']}) exited or its tab was closed. `crew report {task['id']}`.")
                save(task)
            continue
        state, seq = info.get("agent_status"), info.get("completion_seq")
        if state == "blocked":
            if task["notified"] != "blocked":
                task.update(phase="blocked", notified="blocked")
                notify(f"{task['id']} ({task['agent']}) is waiting on an approval or question in tab crew:{task['id']}. "
                       "Ask the captain; don't answer it blindly.")
        elif state == "working":
            task["phase"] = "working"
            if task["notified"] == "blocked":
                task["notified"] = None
            since = task.get("prompted_at") or task["created"]
            if time.time() - since > stale_after and task["notified"] != "stale":
                task["notified"] = "stale"
                notify(f"{task['id']} ({task['agent']}) has been working for {int((time.time() - since) / 60)} minutes.")
        elif state in ("idle", "done"):
            if task["prompted_at"] is None:
                # Startup was stuck on a dialog the captain has now cleared; hand over the brief.
                prompt(task, kickoff(task))
                task = load(tid)
                state = "working"
            else:
                turn_ended = task["prev"] in ("working", "blocked") or (seq is not None and seq != task["seq"])
                never_started = task["prev"] == "prompted" and time.time() - task["prompted_at"] > cfg.get("stall_seconds", 120)
                if turn_ended or never_started:
                    if task["phase"] != "no-report":
                        finished(task)
                elif task["prev"] == "prompted":
                    state = "prompted"  # keep waiting for the turn to start
        task["prev"], task["seq"] = state, seq
        save(task)
    deliver(coordinator, agents, cfg)


def watch(coordinator: str, *, once=False) -> None:
    require_herdr()
    other = watcher_pid()
    if other and other != os.getpid():
        raise CrewError(f"A watcher is already running (pid {other}).")
    write_json(state_dir() / "watch.json", {"pid": os.getpid(), "coordinator": coordinator, "started": time.time()})
    cfg = config()
    print(f"watching for coordinator {coordinator} every {cfg.get('poll_seconds', 5)}s (Ctrl-C to stop)", flush=True)
    try:
        while True:
            try:
                tick(coordinator, cfg)
            except CrewError as error:
                print(f"{time.strftime('%H:%M:%S')} {error}", file=sys.stderr, flush=True)
            if once:
                return
            time.sleep(cfg.get("poll_seconds", 5))
    except KeyboardInterrupt:
        pass
    finally:
        write_json(state_dir() / "watch.json", {})


# ---------------------------------------------------------------- cli

def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="crew", description="Slim Herdr crew: Codex coordinates, Kiro and AGY work.")
    root.add_argument("--version", action="version", version=__version__)
    sub = root.add_subparsers(dest="command", required=True)
    s = sub.add_parser("spawn", help="start a worker in a new worktree + Herdr tab")
    s.add_argument("id")
    s.add_argument("--agent", required=True, help="profile from config/agents.json (kiro, agy, ...)")
    s.add_argument("--repo", required=True)
    s.add_argument("--kind", choices=("build", "scout", "test"), default="build",
                   help="review tasks are spawned automatically after a build")
    group = s.add_mutually_exclusive_group(required=True)
    group.add_argument("--task", help="what to do, in plain words")
    group.add_argument("--task-file")
    s.add_argument("--base", default="HEAD")
    s.add_argument("--no-review", action="store_true", help="skip the automatic AGY review of a build")
    m = sub.add_parser("send", help="message a worker (follow-up, fix request, answer)")
    m.add_argument("id")
    m.add_argument("text")
    sub.add_parser("status", help="list open tasks (no model calls)")
    r = sub.add_parser("report", help="print a task's report, its review, and diff stat")
    r.add_argument("id")
    d = sub.add_parser("done", help="close tabs and remove the worktree; keeps the branch")
    d.add_argument("id")
    d.add_argument("--force", action="store_true")
    d.add_argument("--delete-branch", action="store_true")
    w = sub.add_parser("watch", help="run the event watcher (crew spawn starts it for you)")
    w.add_argument("--coordinator", default=os.environ.get("HERDR_PANE_ID"))
    w.add_argument("--once", action="store_true")
    sub.add_parser("doctor", help="check installed tools and config")
    return root


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "spawn":
            text = Path(args.task_file).read_text() if args.task_file else args.task
            task = spawn(args.id, args.agent, args.repo, args.kind, text, base=args.base,
                         review=False if args.no_review else None)
            note = " (startup is waiting on a dialog; the watcher will tell you)" if task["phase"] == "blocked" else ""
            print(f"{task['id']}: {task['agent']} {task['kind']} started in tab crew:{task['id']}{note}\n"
                  f"worktree {task['worktree']} · branch {task['branch']}\n"
                  "End your turn now; the watcher messages you when it finishes.")
        elif args.command == "send":
            send(args.id, args.text)
            print(f"sent to {args.id}")
        elif args.command == "status":
            print(status())
        elif args.command == "report":
            print(report(args.id))
        elif args.command == "done":
            print(done(args.id, force=args.force, delete_branch=args.delete_branch))
        elif args.command == "watch":
            if not args.coordinator:
                raise CrewError("Pass --coordinator <pane id or agent name>.")
            watch(args.coordinator, once=args.once)
        elif args.command == "doctor":
            print(doctor())
        return 0
    except (CrewError, OSError, ValueError) as error:
        print(f"crew: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
