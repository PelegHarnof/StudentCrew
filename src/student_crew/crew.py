"""StudentCrew: a slim Herdr crew.

Codex coordinates from its own Herdr pane. Workers (Kiro, AGY) run in their own
Herdr tabs and git worktrees. A free watcher process polls Herdr and messages
Codex only when something happened, so the coordinator never polls.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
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
import traceback
from urllib.parse import urlsplit
from uuid import UUID

from . import __version__
from .coordinator import codex_command
from . import archive, quota
from .config import EFFORTS, MODEL_ID, load_config, model_family, model_flags

WINDOWS = os.name == "nt"
if WINDOWS:
    import msvcrt
else:
    import fcntl

ROOT = Path(__file__).resolve().parents[2]
ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,23}")
PANE_RE = re.compile(r"[A-Za-z0-9:._-]{1,128}")
KINDS = ("build", "scout", "review", "test")
ACTIVE = ("starting", "working", "blocked", "waiting-report", "no-report")
ATTENTION_PHASES = {"blocked", "failed", "no-report", "exited", "cleanup-pending"}
WAKE_MODES = ("herdr", "codex-queue")
# Environment that the watcher tab must share with the coordinator (Herdr panes
# inherit the Herdr server's environment, not the caller's).
FORWARDED_ENV = ("CREW_HOME", "CREW_WORKTREES", "CREW_HERDR", "AGY_SETTINGS_PATH", "CODEX_HOME",
                 "CREW_CODEX_REMOTE", "CREW_CODEX_TOKEN_FILE")


class CrewError(Exception):
    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


# ---------------------------------------------------------------- platform helpers

def _replace(src: Path, dst: Path) -> None:
    """Atomic rename. Windows refuses it while another process (indexer, antivirus,
    editor) briefly holds the target open, so retry a few times there."""
    attempts = 6 if WINDOWS else 1
    for attempt in range(attempts):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.05 * (attempt + 1))


@contextmanager
def _exclusive_lock(fd: int, timeout: float = 30.0):
    """Hold an exclusive lock on an open lockfile descriptor.

    POSIX uses blocking flock unless `timeout` is zero. Windows locks one byte at
    offset 0 with msvcrt and waits up to `timeout` seconds. A zero timeout refuses
    a competing owner immediately on either platform.
    """
    if not WINDOWS:
        flags = fcntl.LOCK_EX | (fcntl.LOCK_NB if timeout == 0 else 0)
        try:
            fcntl.flock(fd, flags)
        except BlockingIOError:
            raise CrewError("Another StudentCrew process already holds this lock.") from None
        try:
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
        return
    deadline = time.monotonic() + timeout
    while True:
        os.lseek(fd, 0, os.SEEK_SET)
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            break
        except OSError:
            if timeout == 0:
                raise CrewError("Another StudentCrew process already holds this lock.") from None
            if time.monotonic() >= deadline:
                raise CrewError(f"Timed out after {timeout:.0f}s waiting for another StudentCrew process to release its lock.")
            time.sleep(0.1)
    try:
        yield
    finally:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)


def _windows_process_alive(pid: int) -> bool:
    """Read-only liveness query. os.kill(pid, 0) must not be used on Windows: any
    signal other than CTRL_C_EVENT/CTRL_BREAK_EVENT calls TerminateProcess."""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    STILL_ACTIVE = 259
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return False  # no such process, or not ours to query (matches the POSIX PermissionError case)
    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return False
        return code.value == STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)


def process_alive(pid: int) -> bool:
    if WINDOWS:
        return _windows_process_alive(pid)
    try:
        os.kill(pid, 0)  # POSIX existence probe; sends no signal
    except (ProcessLookupError, PermissionError):
        return False
    return True


def shell_quote(text) -> str:
    """Quote a path for the commands we *print* for the coordinator to run.

    POSIX shells get shlex quoting; on Windows we target PowerShell (Herdr's default
    pane shell there), whose single quotes are literal with '' as the only escape.
    """
    text = str(text)
    if WINDOWS:
        return "'" + text.replace("'", "''") + "'"
    return shlex.quote(text)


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
    return load_config(home() / "config")


def write_json(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    _replace(tmp, path)


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


# ---------------------------------------------------------------- agy trust

DEFAULT_AGY_SETTINGS = Path.home() / ".gemini" / "antigravity-cli" / "settings.json"


def agy_settings_path() -> Path:
    custom = os.environ.get("AGY_SETTINGS_PATH")
    if custom:
        return Path(custom)
    return DEFAULT_AGY_SETTINGS


def private_dir() -> Path:
    """Where private Crew backups live.

    POSIX: ignored state/private in the checkout, with files created 0600.
    Windows: chmod cannot make a file private there, so backups go under the
    per-user %LOCALAPPDATA% profile directory and rely on its default ACL (user,
    SYSTEM, Administrators) instead of a checkout that may sit in a shared folder.
    """
    custom = os.environ.get("CREW_PRIVATE_DIR")
    if custom:
        return Path(custom)
    if WINDOWS and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "StudentCrew" / "private"
    return state_dir() / "private"


def _prepare_secure_file(target: Path, content: str, target_mode: int | None = None) -> Path:
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise CrewError(f"Failed creating directory {target.parent}: {error}")
    fd = None
    tmp_path = None
    try:
        # mkstemp creates the file 0600 on POSIX. On Windows the mode bits only map
        # to the read-only flag; the file inherits its directory's ACL instead.
        fd, tmp_str = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
        tmp_path = Path(tmp_str)
        if target_mode is not None and not WINDOWS:
            try:
                os.fchmod(fd, target_mode)
            except OSError as error:
                raise CrewError(f"Failed to set permissions on temporary file for {target}: {error}")
        try:
            # newline="" keeps the content's own "\n" line endings on every platform.
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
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
    backup before any change (see private_dir), writes atomically, and
    serializes Crew writers using an exclusive lockfile.
    """
    canonical = str(Path(worktree).resolve())
    if not canonical.strip():
        raise CrewError("Worktree path cannot be empty.")

    target_path = Path(settings_path) if settings_path is not None else agy_settings_path()
    try:
        # Lock and replace the settings file itself, leaving any configured link intact.
        target_path = target_path.resolve(strict=target_path.is_symlink())
    except (OSError, RuntimeError) as error:
        raise CrewError(f"Failed resolving AGY settings at {target_path}: {error}") from error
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
        with _exclusive_lock(lock_fd):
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
                b_dir = Path(backup_dir) if backup_dir is not None else (private_dir() / "agy-trust-backups")
                try:
                    b_dir.mkdir(parents=True, exist_ok=True)
                except OSError as error:
                    raise CrewError(f"Failed creating backup directory at {b_dir}: {error}")
                ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
                backup_file = b_dir / f"{ts}Z-settings.json"
                backup_tmp = _prepare_secure_file(backup_file, raw_str, target_mode=0o600)
                try:
                    _replace(backup_tmp, backup_file)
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
                    _replace(settings_tmp, target_path)
                except OSError as error:
                    raise CrewError(f"Failed replacing AGY settings at {target_path}: {error}")
            finally:
                settings_tmp.unlink(missing_ok=True)

            return True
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


def _scan_tasks() -> tuple[list[dict], list[str]]:
    """Readable task records, plus the names of task files that are not valid task
    JSON. Bad files are left untouched for the owner to inspect."""
    rows, bad = [], []
    for path in sorted((state_dir() / "tasks").glob("*.json")):
        try:
            row = read_json(path, None)
        except (OSError, ValueError):
            row = None
        if isinstance(row, dict) and isinstance(row.get("id"), str) and isinstance(row.get("created"), (int, float)):
            rows.append(row)
        elif path.exists():
            bad.append(path.name)
    return sorted(rows, key=lambda r: r["created"]), bad


def all_tasks() -> list[dict]:
    return _scan_tasks()[0]


# ---------------------------------------------------------------- herdr / git

def in_herdr() -> bool:
    return os.environ.get("HERDR_ENV") == "1" and bool(os.environ.get("HERDR_PANE_ID"))


def require_herdr() -> None:
    if not in_herdr():
        raise CrewError("Run this inside a Herdr pane (HERDR_ENV=1 and HERDR_PANE_ID must be inherited).")


def herdr(*args: str, timeout: float = 60) -> dict:
    exe = os.environ.get("CREW_HERDR", "herdr")
    # A .py CREW_HERDR (the test suite's fake) runs with this interpreter, so Windows
    # never routes its arguments through a cmd.exe batch wrapper.
    cmd = [sys.executable, exe, *args] if exe.endswith(".py") else [exe, *args]
    label = " ".join(args[:2])
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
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
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if check and proc.returncode:
        raise CrewError(f"git {args[0]}: {proc.stderr.strip()}")
    return proc.stdout.strip()


def exclude_crew_dir(repo: Path) -> None:
    """Keep worker briefs/reports out of git via the repo's local exclude file."""
    common = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    exclude = common / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    lines = exclude.read_text(encoding="utf-8").splitlines() if exclude.is_file() else []
    if "/.crew/" not in lines:
        with exclude.open("a", encoding="utf-8") as handle:
            handle.write(("" if not lines or lines[-1] == "" else "\n") + "/.crew/\n")


def close_tab(tab_id, *, required=False) -> None:
    if not tab_id:
        return
    try:
        herdr("tab", "close", tab_id)
    except CrewError as error:
        if required and error.code != "tab_not_found":
            raise


def require_local_crew_dir(directory: Path) -> None:
    if directory.is_symlink() or directory.resolve() != directory.parent.resolve() / directory.name:
        raise CrewError(f"Expected a local .crew directory in {directory.parent}")


# ---------------------------------------------------------------- briefs

def render(kind: str, values: dict) -> str:
    text = (home() / "prompts" / f"{kind}.md").read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", str(value))
    return text


def kickoff(task: dict) -> str:
    return (f"You are a StudentCrew {task['kind']} worker. Read your brief at .crew/{task['id']}.brief.md "
            f"and follow it exactly. Write .crew/{task['id']}.report.md as your very last step.")


# ---------------------------------------------------------------- commands

def project_label(repo) -> str:
    """Full checkout path with ~ for the home folder: short, and never ambiguous
    between two projects that share a folder name."""
    path = Path(repo)
    try:
        return "~/" + path.relative_to(Path.home()).as_posix()
    except ValueError:
        return str(path)


def where(task: dict) -> str:
    """Project and merge target, shown in status, reports and every [crew] message."""
    if "target_branch" not in task:
        target = "target unknown (task predates target tracking)"
    elif task["target_branch"]:
        target = f"-> {task['target_branch']}"
    else:
        target = "no merge target (detached/SHA base)"
    return f"{project_label(task['repo'])} {target}"


def resolve_target(repo: Path, base: str, target: str | None) -> str | None:
    """The branch an approved merge should land on. Explicit --target wins; a base
    that names a local branch (or HEAD on a branch) is used as is. A SHA or
    detached base records no target rather than guessing from today's checkout."""
    if target:
        if not git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{target}", check=False):
            raise CrewError(f"--target {target}: {repo} has no local branch with that name.")
        return target
    if base == "HEAD":
        return git(repo, "symbolic-ref", "-q", "--short", "HEAD", check=False) or None
    if git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{base}", check=False):
        return base
    return None


ROLE_MAP = {
    "build": "build",
    "scout": "research",
    "review": "review",
    "test": "test",
}


def task_tab(task: dict) -> str:
    """Label of the worker's Herdr tab, falling back safely for legacy tasks."""
    if task.get("tab_label"):
        return task["tab_label"]
    name = task.get("name", "")
    if name.startswith("crew-"):
        return f"crew:{task['id']}"
    return name or f"crew:{task['id']}"


def worker_name_and_label(tid: str, agent: str, kind: str, parent: dict | None = None) -> tuple[str, str]:
    """Compute Herdr agent name and tab label for a worker.

    Puts agent and role before task:
    - build -> build
    - scout -> research
    - review -> review
    - test -> test

    Herdr agent name limit is 32 characters, matching [a-z][a-z0-9_-]{0,31}.
    If the name exceeds 32 characters, it is shortened deterministically with a
    collision-resistant hash suffix while keeping agent and role up front.
    """
    role = ROLE_MAP.get(kind, kind)

    # Base task identifier for the name
    if parent and parent.get("id"):
        task_base = parent["id"]
    elif kind == "review" and tid.endswith("-r"):
        task_base = tid[:-2]
    elif kind == "review" and re.search(r"-r\d+$", tid):
        task_base = re.sub(r"-r\d+$", "", tid)
    else:
        task_base = tid

    # Sanitize agent: must start with [a-z] and contain only [a-z0-9_-]
    clean_agent = re.sub(r"[^a-z0-9_-]", "-", agent.lower()).strip("-")
    if not clean_agent or not clean_agent[0].isalpha():
        clean_agent = f"a{clean_agent}"
    clean_role = re.sub(r"[^a-z0-9_-]", "-", role.lower()).strip("-")
    clean_task = re.sub(r"[^a-z0-9_-]", "-", task_base.lower()).strip("-")
    if not clean_task:
        clean_task = "task"

    full_candidate = f"{clean_agent}-{clean_role}-{clean_task}"
    if len(full_candidate) <= 32:
        return full_candidate, full_candidate

    # Deterministic collision-resistant hash of full task context
    hash_key = f"{agent}:{kind}:{tid}"
    h = hashlib.sha256(hash_key.encode("utf-8")).hexdigest()[:6]

    # Ensure prefix leaves at least 8 chars for "{task_part}-{h}" (where task_part is at least 1 char)
    prefix = f"{clean_agent}-{clean_role}-"
    if len(prefix) > 24:
        max_agent_len = max(1, 24 - len(clean_role) - 2)
        clean_agent = clean_agent[:max_agent_len].rstrip("-")
        prefix = f"{clean_agent}-{clean_role}-"

    space_for_task_and_hash = 32 - len(prefix)  # always >= 8
    space_for_task = space_for_task_and_hash - 7  # 7 for "-{h}"
    if space_for_task > 0:
        task_part = clean_task[:space_for_task].rstrip("-")
        if task_part:
            name = f"{prefix}{task_part}-{h}"
        else:
            name = f"{prefix.rstrip('-')}-{h}"
    else:
        name = f"{prefix.rstrip('-')}-{h}"

    return name, name


def start_worker(task: dict, profile: dict) -> dict:
    """Retry only a newly-created pane's shell-readiness refusal, never a live agent."""
    deadline = time.monotonic() + 5
    while True:
        try:
            return herdr("agent", "start", task["name"], "--kind", profile["kind"], "--pane", task["pane_id"],
                         "--timeout", str(profile.get("start_timeout_ms", 60000)), "--", *profile.get("args", []),
                         timeout=profile.get("start_timeout_ms", 60000) / 1000 + 10)
        except CrewError as error:
            if "not an available shell" not in str(error) or time.monotonic() >= deadline:
                raise
            agents = herdr("agent", "list").get("agents", [])
            occupied = [a for a in agents if a.get("pane_id") == task["pane_id"] or a.get("name") == task["name"]]
            if occupied:
                # An ambiguous launch is not permission to start a second agent.
                raise CrewError(f"Worker startup is ambiguous in {task['pane_id']}; existing agent left untouched.") from error
            time.sleep(0.25)


def report_is_fresh(task: dict) -> bool:
    try:
        stamp = current_report_path(task).stat().st_mtime_ns
    except (CrewError, KeyError, OSError):
        return False
    if "report_before" in task:
        return stamp != task["report_before"]
    return stamp / 1_000_000_000 >= (task.get("prompted_at") or 0) - 1


def spawn(tid, agent, repo, kind, text, *, base="HEAD", target=None, review=None, parent=None, autowatch=True, computer_apps=()):
    require_herdr()
    cfg = config()
    if autowatch and cfg.get("wake", {}).get("mode", "codex-queue") == "codex-queue":
        wake = coordinator_wake(cfg)  # reject an unbound coordinator before creating work
        if watcher_pid():
            watched = _state("watch.json", {})
            if "wake" not in watched:
                raise CrewError("The running watcher predates queued delivery. Stop its crew:watch tab, then run `crew rebind`.")
            if any(watched["wake"].get(key) != wake.get(key) for key in ("codex_thread", "codex_remote")):
                raise CrewError("The watcher targets another Codex session. If this is the new coordinator, run `crew rebind` first.")
    if not ID_RE.fullmatch(tid):
        raise CrewError("Task id: lowercase letters, digits, dashes; max 24 chars (e.g. login-fix).")
    if agent not in cfg["agents"]:
        raise CrewError(f"Unknown agent {agent!r}. Known: {', '.join(cfg['agents'])}")
    if kind not in KINDS:
        raise CrewError(f"Kind must be one of {', '.join(KINDS)}")
    if task_file(tid).exists():
        raise CrewError(f"Task {tid} already exists. Task ids are permanent (also after `crew done`); pick a new id.")
    if not text.strip():
        raise CrewError("The task description is empty.")
    profile = dict(cfg["agents"][agent])
    computer_settings = None
    if computer_apps:
        from . import computer
        if profile.get("kind") != "agy" or kind != "test":
            raise CrewError("Computer Use is available for AGY test tasks only.")
        computer_settings = computer.settings(computer_apps)
    quota_result = None
    provider = profile.get("kind")
    if cfg.get("quota", {}).get("check_before_spawn", True) and provider in ("agy", "kiro"):
        quota_result = quota.read(provider, state_dir(), ttl=cfg.get("quota", {}).get("cache_seconds", 60))
        if quota.exhausted(quota_result, profile.get("quota_group")):
            raise CrewError(f"{agent} has exhausted its known included allowance. No worker was started; choose another profile explicitly.\n" + quota.describe(quota_result))

    if parent:  # a reviewer shares the builder's worktree read-only
        repo, worktree, branch, base_sha = (Path(parent["repo"]), Path(parent["worktree"]),
                                            parent["branch"], parent["base"])
        target_branch = parent.get("target_branch")
        owns_worktree = False
    else:
        repo = Path(git(repo, "rev-parse", "--show-toplevel"))
        base_sha = git(repo, "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}")
        target_branch = resolve_target(repo, base, target)
        branch = f"crew/{tid}"
        worktrees_dir().mkdir(parents=True, exist_ok=True)
        # Resolved, so Herdr's pane cwd and the exact AGY-trusted path are the same string.
        worktree = worktrees_dir().resolve() / f"{repo.name}-{tid}"
        git(repo, "worktree", "add", "-b", branch, str(worktree), base_sha)
        owns_worktree = True
    crew_dir = worktree / ".crew"
    report = crew_dir / f"{tid}.report.md"
    if review is None:
        review = kind == "build" and cfg.get("review_builds", True)
    name, tab_label = worker_name_and_label(tid, agent, kind, parent=parent)
    task = {"id": tid, "agent": agent, "kind": kind, "task": text.strip(), "repo": str(repo),
            "worktree": str(worktree), "owns_worktree": owns_worktree, "branch": branch, "base": base_sha,
            "report": str(report), "name": name, "tab_label": tab_label, "review": bool(review),
            "parent": parent["id"] if parent else None, "reviewer": None, "phase": "starting",
            "created": time.time(), "prompted_at": None, "prev": None, "seq": None, "notified": None,
            "tab_id": None, "pane_id": None, "starter_pid": os.getpid()}
    if quota_result:
        task["quota"] = quota_result
    if computer_apps:
        task["computer_apps"] = list(computer_apps)
    if not parent or "target_branch" in parent:  # a pre-upgrade builder's reviewer stays "unknown"
        task["target_branch"] = target_branch
    save(task)  # from here on `crew done <id>` can clean up whatever was created

    computer_workspace = None
    try:
        require_local_crew_dir(crew_dir)
        crew_dir.mkdir(exist_ok=True)
        evidence = crew_dir / f"{tid}-evidence"
        for output in (report, evidence):
            if output.exists() or output.is_symlink():
                raise CrewError(f"Task output path already exists at {output}")
        exclude_crew_dir(repo)
        values = {"ID": tid, "KIND": kind, "TASK": text.strip(), "WORKTREE": worktree, "BRANCH": branch,
                  "BASE": base_sha, "REPORT": report, "EVIDENCE": evidence,
                  "PARENT_ID": parent["id"] if parent else "", "PARENT_REPORT": parent["report"] if parent else ""}
        brief = render(kind, values)
        if computer_apps:
            brief += ("\n## Native Computer Use\nUse the studentcrew-computer MCP tools for these apps only: "
                      + ", ".join(computer_apps) + ". Read get_app_state before each action and verify the result afterward. "
                      "Stop on an app stop request or permission error. Do not change privacy/security settings. "
                      "Test only the flows in this brief. Record exact steps and outcomes, including anything blocked.\n")
            computer_workspace = computer.workspace(crew_dir, computer_settings)
            profile["args"] = [*profile.get("args", []), "--add-dir", str(computer_workspace)]
        with (crew_dir / f"{tid}.brief.md").open("x", encoding="utf-8") as handle:
            handle.write(brief)
        tab = herdr("tab", "create", "--cwd", str(worktree), "--label", task["tab_label"], "--no-focus")
        task["tab_id"] = tab["tab"]["tab_id"]
        task["pane_id"] = tab["root_pane"]["pane_id"]
        save(task)
    except (CrewError, OSError, KeyError, TypeError) as error:
        task.pop("starter_pid", None)
        task.update(phase="failed", error=f"setup failed before the agent started: {error}")
        save(task)
        raise CrewError(f"{error}\n{tid} was recorded as failed. Inspect the worktree before running `crew done {tid}`.") from error

    try:
        if profile.get("kind") == "agy" and cfg.get("trust_agy_worktrees", True):
            try:
                trust_agy_worktree(worktree)
                if computer_workspace:
                    trust_agy_worktree(computer_workspace)
            except OSError as error:
                raise CrewError(f"Failed to register AGY trust for {worktree}: {error}")
        started = start_worker(task, profile)
        if computer_workspace:
            # Some AGY versions expose workspace MCP tools from the second turn.
            started = herdr("agent", "prompt", task["name"],
                            "Reply READY. This startup check needs no tools or actions.",
                            "--wait", "--timeout", "45000", timeout=55)
            if (started.get("agent") or {}).get("agent_status") == "blocked":
                raise CrewError("AGY was blocked during Computer Use startup", code="agent_not_ready")
    except CrewError as error:
        task.pop("starter_pid", None)
        task["phase"] = "blocked" if error.code == "agent_not_ready" else "failed"
        task["error"] = str(error)
        save(task)
        if task["phase"] == "failed":
            raise
        if autowatch:
            ensure_watcher()
        return task  # startup dialog (trust/sign-in); the watcher will report it
    task["seq"] = (started.get("agent") or {}).get("completion_seq")
    task.pop("starter_pid", None)
    try:
        prompt(task, kickoff(task))
    except (CrewError, OSError) as error:
        task.update(phase="failed", error=f"Could not deliver the initial brief: {error}")
        save(task)
        raise
    if autowatch:
        ensure_watcher()
    return task


def prompt(task: dict, text: str) -> None:
    if task["phase"] in ("closed", "cleanup-pending"):
        raise CrewError(f"{task['id']} is {task['phase']}.")
    try:
        task["report_before"] = current_report_path(task).stat().st_mtime_ns
    except FileNotFoundError:
        task["report_before"] = None
    herdr("agent", "prompt", task.get("name") or f"crew-{task['id']}", text)
    # "prompted" is not "working": the agent may still look idle for a moment after submission.
    task.update(phase="working", prompted_at=time.time(), prev="prompted", notified=None, report_wait_started=None)
    save(task)


def send(tid: str, text: str) -> dict:
    require_herdr()
    with state_lock():
        task = load(tid)
        prompt(task, text)
        return task


def report(tid: str) -> str:
    task = load(tid)
    out = [f"# {tid} · {task['agent']} · {task['kind']} · {task['phase']}",
           f"project: {where(task)} · branch {task['branch']} · base {task['base'][:12]}"]
    if task.get("merged"):
        out.append(f"merged into {task['merged']['into']} at {task['merged']['head'][:12]}")
    if task.get("error"):
        out.append(f"error: {task['error']}")
    out.append(_read_or(report_path(task), "(no report yet)"))
    if task.get("reviewer"):
        reviewer = load(task["reviewer"])
        out += [f"\n# review {reviewer['id']} · {reviewer['agent']} · {reviewer['phase']}",
                _read_or(report_path(reviewer), "(no review yet)")]
    if task["kind"] == "build" and Path(task["worktree"]).is_dir():
        stat = git(task["worktree"], "diff", "--stat", f"{task['base']}..HEAD", check=False)
        dirty = git(task["worktree"], "status", "--porcelain", check=False)
        out += ["\n# diff vs base", stat or "(no commits)"]
        if dirty:
            out.append(f"uncommitted: {len(dirty.splitlines())} file(s)")
        out.append(f"full diff: git -C {shell_quote(task['worktree'])} diff {task['base'][:12]}..HEAD")
        if task.get("owns_worktree") and not task.get("merged"):
            out.append(f"after the captain approves: crew merge {tid}  (refuses unless {project_label(task['repo'])} "
                       f"is clean and on {task.get('target_branch') or 'an explicit --into branch'})")
    return "\n".join(out)


def _read_or(path, fallback: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").strip() or fallback
    except FileNotFoundError:
        return fallback


def current_report_path(task: dict) -> Path:
    current = Path(task["report"])
    require_local_crew_dir(current.parent)
    if current.is_symlink() or (current.exists() and not current.is_file()):
        raise CrewError(f"Expected a regular report file at {current}")
    return current


def report_path(task: dict) -> Path:
    current = current_report_path(task)
    if current.is_file() or not task.get("archive"):
        return current
    return Path(task["archive"]) / f"{task['id']}.report.md"


@contextmanager
def state_lock(name="cleanup", *, timeout=30.0):
    fd = os.open(state_dir() / f"{name}.lock", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        with _exclusive_lock(fd, timeout=timeout):
            yield
    finally:
        os.close(fd)


def done(tid: str, *, force=False, delete_branch=False) -> str:
    with state_lock():
        return _done(tid, force=force, delete_branch=delete_branch)


def _check_cleanup_inputs(task: dict, rows: list[dict], *, force: bool) -> None:
    if task["owns_worktree"] and Path(task["worktree"]).is_dir():
        dirty = git(task["worktree"], "status", "--porcelain")
        if dirty and not force:
            raise CrewError(f"{task['id']} has uncommitted changes in {task['worktree']}. Commit them, or use --force to discard.")
        crew_dir = Path(task["worktree"]) / ".crew"
        require_local_crew_dir(crew_dir)
        if not force:
            ignored = git(task["worktree"], "ls-files", "--others", "--ignored", "--exclude-standard",
                          "--directory", "--no-empty-directory", "--", ".", ":(top,exclude).crew")
            if ignored:
                raise CrewError(
                    "This worktree contains Git-ignored files outside .crew. "
                    "Move files you want to keep, or use --force to discard them. Worktree kept."
                )
        known = {f"{row['id']}.{suffix}" for row in rows for suffix in ("brief.md", "report.md", "settings.json")}
        if task.get("computer_apps"):
            known.add("computer/.agents/mcp_config.json")
        other = [p for p in crew_dir.rglob("*") if (p.is_file() or p.is_symlink()) and p.relative_to(crew_dir).as_posix() not in known]
        if other and not force:
            raise CrewError("Task evidence or extra .crew files are not covered by the text archive. Move them to permanent storage before cleanup, or use --force to discard them. Worktree kept.")


def _stop_for_cleanup(task: dict) -> None:
    tab = task.get("tab_id")
    pids = set(task.get("cleanup_pids", []))
    if task["phase"] == "closed" and not pids and (not tab or not Path(task["worktree"]).is_dir()):
        return
    if tab and task.get("pane_id"):
        try:
            result = herdr("pane", "process-info", "--pane", task["pane_id"])
        except CrewError as error:
            if error.code != "pane_not_found":
                raise
        else:
            info = result.get("process_info")
            if not isinstance(info, dict) or info.get("pane_id") != task["pane_id"]:
                raise CrewError(f"Could not verify the worker pane for {task['id']}. Worktree kept.")
            candidates = [info.get("shell_pid")]
            candidates += [process.get("pid") for process in info.get("foreground_processes", [])]
            pids.update(pid for pid in candidates if type(pid) is int and pid > 0)
    task.update(phase="cleanup-pending", cleanup_pids=sorted(pids))
    save(task)
    close_tab(tab, required=True)
    task["tab_id"] = None
    save(task)
    deadline = time.monotonic() + 5
    while any(process_alive(pid) for pid in pids):
        if time.monotonic() >= deadline:
            raise CrewError(f"A worker process for {task['id']} is still running. Worktree kept. Retry cleanup after it exits.")
        time.sleep(0.05)
    task.pop("cleanup_pids", None)
    save(task)


def _done(tid: str, *, force=False, delete_branch=False) -> str:
    task = load(tid)
    rows = [task, *(t for t in all_tasks() if t.get("parent") == tid)]
    for row in rows:
        pid = row.get("starter_pid")
        if row["phase"] == "starting" and type(pid) is int and pid > 0 and process_alive(pid):
            raise CrewError(f"A worker for {tid} is still starting. Retry cleanup after startup finishes.")
    settings = config().get("archive", {})
    archive_options = {"max_bytes": settings.get("max_bytes", 128 * 1024 * 1024),
                       "max_file_bytes": settings.get("max_file_bytes", 256 * 1024)}
    root = state_dir() / "archives"
    try:
        _check_cleanup_inputs(task, rows, force=force)
        archive.preserve(rows, root, check_only=True, **archive_options)
        for row in rows:
            _stop_for_cleanup(row)
        _check_cleanup_inputs(task, rows, force=force)
        snapshots = archive.preserve(rows, root, **archive_options)
    except archive.ArchiveError as error:
        raise CrewError(str(error)) from error
    for row in rows:
        row["archive"] = snapshots[row["id"]]
        save(row)  # record the durable copy before removing the worktree
    if task["owns_worktree"] and Path(task["worktree"]).is_dir():
        remove_worktree(task, force)
    for row in rows:
        row["phase"] = "closed"
        row.setdefault("closed_at", time.time())
        save(row)
    if not task["owns_worktree"]:
        return f"{tid} closed."
    unused = git(task["repo"], "rev-list", "--count", f"{task['base']}..{task['branch']}", check=False) == "0"
    if delete_branch or unused:
        git(task["repo"], "branch", "-D" if force or unused else "-d", task["branch"])
        return f"{tid} closed; branch {task['branch']} deleted{' (it had no commits)' if unused else ''}."
    if task.get("merged"):
        return f"{tid} closed; branch {task['branch']} kept (merged into {task['merged']['into']})."
    return (f"{tid} closed; branch {task['branch']} kept, not merged.\n"
            f"merge after approval: crew merge {tid}  ({where(task)})")


def remove_worktree(task: dict, force: bool) -> None:
    # On Windows a just-closed tab's shell can hold the directory open for a moment.
    attempts = 4 if WINDOWS else 1
    for attempt in range(attempts):
        try:
            git(task["repo"], "worktree", "remove", *(["--force"] if force else []), task["worktree"])
            return
        except CrewError as error:
            if attempt == attempts - 1:
                raise CrewError(f"{error}. If a program still has files open in {task['worktree']}, "
                                "close it and run `crew done` again.") from error
            time.sleep(0.5)


def status() -> str:
    agents = []
    if in_herdr():
        try:
            agents = herdr("agent", "list").get("agents", [])
        except CrewError:
            pass
    live = {a.get("name"): a.get("agent_status") for a in agents}
    tasks, bad = _scan_tasks()
    rows = [t for t in tasks if t.get("phase") != "closed"]
    lines = watcher_lines(agents)
    lines += [f"unreadable task file (left as is; fix or move it): state/tasks/{name}" for name in bad]
    if not rows:
        lines.append("no open tasks")
    else:
        lines.append(f"{'ID':<26}{'AGENT':<8}{'KIND':<8}{'PHASE':<11}{'HERDR':<9}{'AGE':<6}PROJECT")
        for t in rows:
            age = f"{int((time.time() - t['created']) / 60)}m"
            tname = t.get("name") or f"crew-{t['id']}"
            lines.append(f"{t['id']:<26}{t.get('agent', '?'):<8}{t.get('kind', '?'):<8}{t.get('phase', '?'):<11}"
                         f"{live.get(tname, '-'):<9}{age:<6}{where(t) if 'repo' in t else '?'}")
            if t.get("error"):
                lines.append(f"  error ({t['id']}): {t['error']}")
    evs = delivered_events(5)
    if evs:
        lines.append("recent notices:")
        for ev in reversed(evs):
            t_str = time.strftime("%H:%M", time.localtime(ev["time"])) if ev.get("time") else ""
            tid = ev.get("id") or "?"
            evt = ev.get("event") or "notice"
            diag = f" [error: {ev['error']}]" if ev.get("error") else ""
            lines.append(f"  {t_str} {tid} ({evt}): {ev.get('text', '')}{diag}".strip())
    return "\n".join(lines)


def _report_fields(task: dict) -> dict[str, str]:
    """Read a bounded report excerpt; missing reports never imply success."""
    try:
        with report_path(task).open(encoding="utf-8", errors="replace") as handle:
            text = handle.read(32768)
    except (CrewError, KeyError, OSError):
        return {}
    fields = {}
    for line in text.splitlines():
        key, sep, value = line.partition(":")
        key = key.strip().lower()
        if sep and key in ("status", "summary", "verdict") and key not in fields:
            fields[key] = value.strip()[:240]
    return fields


def summary(*, hours: int = 24, limit: int = 10) -> str:
    """Catch up from recorded state, without prompting agents or consuming notices."""
    if hours < 1 or limit < 1:
        raise CrewError("Summary --hours and --limit must be positive integers.")
    cutoff = time.time() - hours * 3600
    tasks, bad = _scan_tasks()
    by_id = {task["id"]: task for task in tasks}
    events = _state("events.json", [])
    event_times = {}
    for event in events:
        stamp = event.get("time", 0)
        if isinstance(stamp, (int, float)):
            tid = event.get("id")
            event_times[tid] = max(event_times.get(tid, 0), stamp)
    groups = {name: [] for name in (
        "Needs attention", "Awaiting your merge approval", "Reports ready",
        "In progress", "Recently merged", "Recently closed")}
    for task in tasks:
        if task.get("parent") or task.get("kind") == "review":
            continue  # show a review with its builder, not as another task
        phase = task.get("phase", "unknown")
        merged = task.get("merged") or {}
        stamps = [task.get(key, 0) for key in ("created", "reported_at", "reviewed_at", "closed_at")]
        stamps += [merged.get("at", 0), event_times.get(task["id"], 0)]
        recent = max(value for value in stamps if isinstance(value, (int, float)))
        if (merged or phase == "closed") and recent < cutoff:
            continue
        fields = _report_fields(task) if phase in ("reported", "reviewed", "closed") or merged else {}
        detail = ""
        if merged:
            group, label = "Recently merged", f"merged into {merged.get('into', '?')}"
        elif phase == "closed":
            group, label = "Recently closed", "closed; no merge recorded"
        elif phase in ATTENTION_PHASES:
            group, label = "Needs attention", phase
            detail = str(task.get("error") or ("Inspect the remaining worktree and retry cleanup."
                         if phase == "cleanup-pending" else "Inspect the worker tab and task report."))[:240]
        elif phase == "reported" and task.get("kind") == "build" and task.get("review") and task.get("error"):
            group, label = "Needs attention", "review could not start"
            detail = str(task["error"])[:240]
        elif fields.get("status", "").lower() in ("fail", "failed", "blocked", "needs-decision"):
            group, label = "Needs attention", f"worker reported {fields['status']}"
        elif phase == "reviewing":
            review = by_id.get(task.get("reviewer"))
            if review is None:
                group, label = "Needs attention", "review record unavailable"
            elif review.get("phase") in ATTENTION_PHASES or review.get("phase") == "closed":
                group, label = "Needs attention", f"reviewer {review['phase']}"
                detail = str(review.get("error") or f"Inspect the reviewer report and tab for {review['id']}.")[:240]
            else:
                group, label = "In progress", phase
        elif phase == "reviewed":
            review = by_id.get(task.get("reviewer"), {})
            verdict = _report_fields(review).get("verdict", "").lower()
            if verdict == "approve":
                group, label = "Awaiting your merge approval", "review approved; not merged"
            elif verdict in ("changes-needed", "needs-decision"):
                group, label = "Needs attention", f"review: {verdict}"
            else:
                group, label = "Reports ready", "review finished; verdict unavailable"
        elif phase == "reported":
            group, label = "Reports ready", "worker report ready"
        else:
            group, label = "In progress", phase
        detail = detail or fields.get("summary", "")
        project = where(task) if task.get("repo") else "project unknown"
        line = f"- {task['id']} · {project}: {label}"
        if detail:
            line += f"\n  {detail}"
        if phase != "closed" or task.get("archive"):
            line += f"\n  Details: crew report {task['id']}"
        groups[group].append((recent, line))
    lines = [f"StudentCrew catch-up · recent activity: past {hours} hours",
             "All open tasks are included. This reads recorded state; it does not check live agents."]
    for name, rows in groups.items():
        if rows:
            lines += ["", f"{name} ({len(rows)}):"]
            lines += [line for _, line in sorted(rows, reverse=True)[:limit]]
            if len(rows) > limit:
                lines.append(f"  {len(rows) - limit} more; increase --limit to show them.")
    if not any(groups.values()):
        lines += ["", "No open tasks or recent recorded completions."]
    pending = len(_state("outbox.json", []))
    if pending:
        lines += ["", f"{pending} coordinator update(s) still queued; left untouched."]
    if bad:
        lines += ["", "Unreadable task records (left untouched): " + ", ".join(bad)]
    lines += ["", "Older closed tasks without recent timestamps may be absent; cleaned-up reports may be unavailable."]
    return "\n".join(lines)


def merge(tid: str, *, into: str | None = None) -> str:
    """Merge crew/<id> into its recorded target branch, only when that is safe.

    For the coordinator to run after the captain approved the merge. Refuses when
    the project checkout is on another branch, has uncommitted tracked changes, or
    the worker left uncommitted work. Never switches branches, stashes, forces or
    pushes. A conflict is left in place for the captain to resolve or abort.
    """
    task = load(tid)
    if not task.get("owns_worktree"):
        raise CrewError(f"{tid} is a review; merge its build task {task.get('parent')} instead.")
    if task.get("merged"):
        raise CrewError(f"{tid} was already merged into {task['merged']['into']}.")
    repo, branch = task["repo"], task["branch"]
    recorded = task.get("target_branch")
    if recorded and into and into != recorded:
        raise CrewError(f"{tid} targets {recorded}, not {into}. Ask the captain before merging elsewhere.")
    target = recorded or into
    if not target:
        reason = "it predates target tracking" if "target_branch" not in task else "it was based on a SHA or detached HEAD"
        raise CrewError(f"{tid} has no recorded merge target ({reason}). Confirm the branch with the captain, "
                        f"then run `crew merge {tid} --into <branch>`.")
    current = git(repo, "symbolic-ref", "-q", "--short", "HEAD", check=False)
    if current != target:
        raise CrewError(f"{project_label(repo)} is on {current or 'a detached HEAD'}, not {target}. Nothing was merged; "
                        f"switch it to {target} yourself (keeping any work there), then rerun.")
    dirty = git(repo, "status", "--porcelain", "--untracked-files=no")
    if dirty:
        raise CrewError(f"{project_label(repo)} has uncommitted changes on {target}. Nothing was merged; "
                        "commit or stash them first.")
    if Path(task["worktree"]).is_dir() and git(task["worktree"], "status", "--porcelain"):
        raise CrewError(f"{tid}'s worktree has uncommitted changes; ask the worker to commit them first.")
    if git(repo, "rev-list", "--count", f"{target}..{branch}") == "0":
        raise CrewError(f"{branch} has nothing that is not already in {target}.")
    proc = subprocess.run(["git", "-C", repo, "merge", "--no-edit", branch], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode:
        raise CrewError(f"git merge {branch} into {target} stopped: {(proc.stderr or proc.stdout).strip()[:400]}\n"
                        f"Resolve it in {repo}, or run `git -C {shell_quote(repo)} merge --abort`.")
    head = git(repo, "rev-parse", "HEAD")
    task["merged"] = {"into": target, "head": head, "at": time.time()}
    save(task)
    return f"merged {branch} into {target} in {project_label(repo)} (now {head[:12]}). Run checks, then `crew done {tid}`."


def model_settings(agent=None) -> str:
    lines = []
    for name, profile in config()["agents"].items():
        if agent is not None and name != agent:
            continue
        if profile.get("kind") not in ("kiro", "agy"):
            continue
        _, flags = model_flags(profile.get("args", []), {})
        model = flags.get("model")
        _, encoded_effort = model_family(model) if profile["kind"] == "agy" else (model, None)
        effort = flags.get("effort", encoded_effort)
        group = f" (quota: {profile['quota_group']})" if profile.get("quota_group") else ""
        lines.append(f"{name}: {model or 'provider default'} · effort {effort or 'provider default'}{group}")
    if agent is not None and not lines:
        raise CrewError(f"Unknown Kiro or AGY profile: {agent}")
    return "\n".join(lines)


def set_model(agent, *, model=None, effort=None, quota_group=None, reset=False) -> None:
    directory = home() / "config"
    path = directory / "agents.local.json"
    with state_lock("models"):
        if path.is_symlink():
            raise CrewError("Update the linked agents.local.json directly")
        local = read_json(path, {})
        if not isinstance(local, dict):
            raise ValueError("agents.local.json must contain a JSON object")
        profiles = load_config(directory, local)["agents"]
        profile = profiles.get(agent, {})
        if profile.get("kind") not in ("kiro", "agy"):
            raise CrewError(f"Unknown Kiro or AGY profile: {agent}")
        overrides = local.get("models", {})
        if reset:
            if agent not in overrides:
                return
            del overrides[agent]
        else:
            overrides[agent] = model_selection(profile, dict(overrides.get(agent, {})),
                                               model, effort, quota_group)
        if overrides:
            local["models"] = overrides
        else:
            local.pop("models", None)
        mode = path.stat().st_mode & 0o777 if path.is_file() else 0o600
        temporary = _prepare_secure_file(path, json.dumps(local, indent=2) + "\n", mode)
        try:
            _replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def model_selection(profile, selection, model, effort, quota_group):
    _, flags = model_flags(profile.get("args", []), {})
    if model is not None:
        if not MODEL_ID.fullmatch(model):
            raise ValueError("Use the provider's model ID (slug)")
        selection["model"] = model
    if effort is not None:
        selection["effort"] = None if effort == "default" else effort
    if profile["kind"] == "kiro":
        if quota_group is not None:
            raise ValueError("--quota-group is for AGY profiles")
        return selection

    current = flags.get("model")
    family, encoded_effort = model_family(model or current)
    if model is not None and family != model_family(current)[0] and not quota_group:
        raise ValueError("When changing AGY model families, pass --quota-group from crew quota")
    if quota_group is not None:
        if not quota_group.strip():
            raise ValueError("--quota-group must name an AGY quota group")
        selection["quota_group"] = quota_group.strip()

    if encoded_effort and (model is not None or effort is not None):
        if effort in EFFORTS:
            selection["model"] = f"{family}-{effort}"
        if effort is None:
            selection["effort"] = encoded_effort
    return selection


def doctor() -> str:
    lines = [f"studentcrew {__version__}",
             f"python   {sys.version.split()[0]} ({sys.executable})"]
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
        mode = cfg.get("wake", {}).get("mode", "herdr")
        if mode not in WAKE_MODES:
            lines.append(f"config error: wake.mode {mode!r} must be one of {', '.join(WAKE_MODES)}")
    except (OSError, ValueError, KeyError) as error:
        lines.append(f"config error: {error}")
    lines += watcher_lines([])
    return "\n".join(lines)


# ---------------------------------------------------------------- watcher

def _state(name: str, default):
    """Read a small state file; an unreadable one counts as the default."""
    try:
        data = read_json(state_dir() / name, default)
    except (OSError, ValueError):
        return default
    return data if isinstance(data, type(default)) else default


def watcher_pid():
    pid = _state("watch.json", {}).get("pid")
    if not isinstance(pid, int) or pid <= 0:
        return None
    return pid if process_alive(pid) else None


def watcher_lines(agents: list[dict]) -> list[str]:
    """Watcher state for status/doctor: target pane, staleness, queued messages."""
    pending = len(_state("outbox.json", []))
    pid = watcher_pid()
    if not pid:
        line = "watcher: not running"
        if pending:
            line += f"; {pending} undelivered message(s) in state/outbox.json (`crew rebind` starts a watcher for this pane)"
        return [line]
    info = _state("watch.json", {})
    target = info.get("coordinator")
    notes = []
    if agents and not any(target in (a.get("pane_id"), a.get("name")) for a in agents):
        notes.append("that pane has no agent now (stale?)")
    here = os.environ.get("HERDR_PANE_ID")
    if in_herdr() and here != target:
        notes.append(f"this pane is {here}")
    bound = info.get("wake", {})
    current_thread = os.environ.get("CODEX_THREAD_ID")
    if in_herdr() and bound.get("codex_thread") and current_thread and bound["codex_thread"] != current_thread:
        notes.append("watcher targets another Codex session")
    lines = [f"watcher: running (pid {pid}) -> coordinator {target}" + (f" [{'; '.join(notes)}]" if notes else "")]
    if bound.get("mode") == "codex-queue":
        lines.append(f"delivery: codex-queue -> session {bound.get('codex_thread', '?')} at {bound.get('codex_remote', '?')}")
    if pending:
        lines.append(f"outbox: {pending} undelivered message(s)")
    health = _state("watch-health.json", {})
    if health.get("pid") == pid and health.get("error"):
        lines.append(f"watcher last error: {health['error']}")
    if notes:
        lines.append("If this pane is the coordinator now (for example after a restart), run `crew rebind`. "
                     "Don't rebind away from a coordinator chat that is still in use.")
    return lines


def rebind(pane: str | None = None) -> str:
    """Update the watcher binding, keeping queued messages."""
    require_herdr()
    here = os.environ["HERDR_PANE_ID"]
    pane = pane or here
    if not PANE_RE.fullmatch(pane):
        raise CrewError(f"Unexpected pane id {pane!r}.")
    wake = coordinator_wake(config())
    if wake["mode"] == "codex-queue" and pane != here:
        raise CrewError("Run `crew rebind` inside the destination coordinator. Queued delivery uses that chat's connection.")
    pending = len(_state("outbox.json", []))
    pid = watcher_pid()
    if not pid:
        if os.environ.get("CREW_NO_AUTOWATCH") == "1":
            return "no watcher is running (CREW_NO_AUTOWATCH=1, so none was started)."
        ensure_watcher(pane)
        return f"no watcher was running; started one for {pane}. {pending} queued message(s) will go there."
    info = _state("watch.json", {})
    if wake["mode"] == "codex-queue" and "wake" not in info:
        raise CrewError("The running watcher predates queued delivery. Stop its crew:watch tab, then run `crew rebind`.")
    old = info.get("coordinator")
    info.update(coordinator=pane, wake=wake, rebound_at=time.time())
    write_json(state_dir() / "watch.json", info)
    return f"watcher (pid {pid}) now wakes {pane} instead of {old}; {pending} queued message(s) kept for it."


def coordinator_wake(cfg: dict, *, thread: str | None = None, inherit: bool = True) -> dict:
    """Bind delivery to this coordinator's session and private local server."""
    wake = dict(cfg.get("wake", {}))
    wake.setdefault("mode", "codex-queue")
    if wake["mode"] != "codex-queue":
        return wake
    if inherit:
        wake["codex_thread"] = thread or os.environ.get("CODEX_THREAD_ID") or wake.get("codex_thread")
        wake["codex_remote"] = os.environ.get("CREW_CODEX_REMOTE") or wake.get("codex_remote")
        wake["codex_token_file"] = os.environ.get("CREW_CODEX_TOKEN_FILE") or wake.get("codex_token_file")
    try:
        UUID(wake["codex_thread"])
        remote = urlsplit(wake["codex_remote"])
        valid = (remote.scheme == "ws" and remote.hostname == "127.0.0.1" and remote.port
                 and not remote.username and not remote.password and not remote.query and not remote.fragment
                 and remote.path in ("", "/") and Path(wake["codex_token_file"]).is_file())
    except (TypeError, ValueError, AttributeError):
        valid = False
    if not valid:
        raise CrewError("Queued updates need this coordinator's session and local server. Start it with `crew` inside Herdr; "
                        "an expired connection needs a fresh launch and `crew rebind`. No terminal input was sent.")
    return wake


def watcher_launch(coordinator: str) -> tuple[list[str], str]:
    """Herdr `tab create` arguments and the command text for the watcher tab.

    Herdr has no argv execution for a new tab: `pane run` types text into the pane's
    shell. The contract: every value (interpreter, coordinator pane, crew env)
    travels as `tab create --env KEY=VALUE`, and the typed command never contains
    them. POSIX: the absolute bin/crew-watch path, shlex-quoted (sh, bash, zsh, dash).
    Windows: the tab starts in bin and runs .\\crew-watch.cmd, which is valid in
    both PowerShell and cmd.exe and needs no quoting at all.
    """
    if not PANE_RE.fullmatch(coordinator or ""):
        raise CrewError(f"Unexpected coordinator pane id {coordinator!r}.")
    env = {"CREW_WATCH_PYTHON": sys.executable, "CREW_WATCH_COORDINATOR": coordinator}
    env.update({key: os.environ[key] for key in FORWARDED_ENV if os.environ.get(key)})
    wake = coordinator_wake(config())
    if wake["mode"] == "codex-queue":
        env.update(CREW_WATCH_CODEX_THREAD=wake["codex_thread"],
                   CREW_CODEX_REMOTE=wake["codex_remote"], CREW_CODEX_TOKEN_FILE=wake["codex_token_file"])
    args = ["--cwd", str(ROOT / "bin") if WINDOWS else str(home()), "--label", "crew:watch", "--no-focus"]
    for key, value in env.items():
        args += ["--env", f"{key}={value}"]
    command = ".\\crew-watch.cmd" if WINDOWS else shlex.quote(str(ROOT / "bin" / "crew-watch"))
    return args, command


def ensure_watcher(pane: str | None = None) -> None:
    """Start the watcher in its own Herdr tab, targeting the calling (coordinator) pane.
    A running watcher is never retargeted implicitly; that takes `crew rebind`."""
    if watcher_pid():
        if config().get("wake", {}).get("mode", "codex-queue") == "codex-queue" and "wake" not in _state("watch.json", {}):
            raise CrewError("The running watcher predates queued delivery. Stop its crew:watch tab, then run `crew rebind`.")
        return
    if os.environ.get("CREW_NO_AUTOWATCH") == "1":
        return
    args, command = watcher_launch(pane or os.environ["HERDR_PANE_ID"])
    tab = herdr("tab", "create", *args)
    herdr("pane", "run", tab["root_pane"]["pane_id"], command)


def task_title(task: dict | str) -> str:
    """Format a task ID into a readable title (e.g. 'public-docs' -> 'Public docs')."""
    tid = task["id"] if isinstance(task, dict) else str(task)
    words = re.split(r"[-_]+", tid.strip())
    words = [w for w in words if w]
    if not words:
        return tid
    words[0] = words[0].capitalize()
    return " ".join(words)


def agent_label(agent: str) -> str:
    """Readable display name for an agent profile."""
    if not agent:
        return "?"
    if agent == "agy":
        return "AGY"
    if agent == "agy-unattended":
        return "AGY unattended"
    return agent.capitalize()


def task_meta(task: dict, **extra) -> dict:
    meta = {
        "id": task.get("id"),
        "title": task_title(task),
        "agent": task.get("agent"),
        "kind": task.get("kind"),
        "repo": task.get("repo"),
        "target_branch": task.get("target_branch"),
        "branch": task.get("branch"),
        "tab": task_tab(task),
        "phase": task.get("phase"),
    }
    meta.update(extra)
    return meta


def record_event(item: dict) -> None:
    """Record delivered notice metadata in durable state for unambiguous coordinator lookup."""
    path = state_dir() / "events.json"
    events = read_json(path, [])
    meta = item.get("metadata", {})
    record = {
        "id": item.get("task_id") or meta.get("id"),
        "title": meta.get("title") or (task_title(item["task_id"]) if item.get("task_id") else ""),
        "event": item.get("event", ""),
        "agent": meta.get("agent", ""),
        "kind": meta.get("kind", ""),
        "reviewer": meta.get("reviewer", ""),
        "repo": meta.get("repo", ""),
        "target_branch": meta.get("target_branch"),
        "branch": meta.get("branch"),
        "tab": meta.get("tab"),
        "error": item.get("error") or meta.get("error"),
        "time": item.get("time", time.time()),
        "text": item.get("text", "") if isinstance(item, dict) else str(item),
    }
    events.append(record)
    if len(events) > 100:
        events = events[-100:]
    write_json(path, events)


def delivered_events(limit: int = 10) -> list[dict]:
    """Recent delivered notices in chronological order."""
    path = state_dir() / "events.json"
    events = read_json(path, [])
    return events[-limit:]


def notify(text: str, *, task_id: str | None = None, urgent: bool = True,
           event: str = "", metadata: dict | None = None, error: str | None = None,
           now: float | None = None) -> None:
    path = state_dir() / "outbox.json"
    pending = read_json(path, [])
    item = {
        "text": text,
        "task_id": task_id,
        "urgent": bool(urgent),
        "event": event,
        "error": error,
        "time": time.time() if now is None else now,
        "metadata": metadata or {},
    }
    pending.append(item)
    write_json(path, pending)


def deliver(coordinator: str, agents: list[dict], cfg: dict, *, now: float | None = None) -> bool:
    if now is None:
        now = time.time()
    path = state_dir() / "outbox.json"
    pending = read_json(path, [])
    if not pending:
        return False

    wake = cfg.get("wake", {})
    group_delay = wake.get("group_delay", 10.0)
    max_group_delay = wake.get("max_group_delay", 30.0)

    # Normalize entries to support both legacy plain string entries and structured records
    normalized = []
    for item in pending:
        if isinstance(item, str):
            normalized.append({"text": item, "urgent": True, "time": now, "task_id": None, "event": "notice", "metadata": {}})
        elif isinstance(item, dict):
            normalized.append(item)

    has_urgent = any(item.get("urgent", True) for item in normalized)

    if not has_urgent:
        tasks, _ = _scan_tasks()
        active_count = sum(1 for t in tasks if t.get("phase") in ACTIVE)

        times = [item.get("time", now) for item in normalized]
        earliest = min(times) if times else now
        latest = max(times) if times else now

        if now - earliest >= max_group_delay:
            pass  # bounded delay elapsed: do not postpone indefinitely
        elif now - latest >= group_delay:
            pass  # quiet window elapsed
        elif active_count == 0:
            pass  # no other active workers running to group with
        else:
            return False  # hold completions for grouping

    mode = wake.get("mode", "codex-queue")
    kept = f"{len(pending)} message(s) kept in state/outbox.json"
    if mode not in WAKE_MODES:
        raise CrewError(f"wake.mode {mode!r} must be one of {', '.join(WAKE_MODES)}; fix config/agents*.json. {kept}.")

    message = "\n".join(f"[crew] {item.get('text', str(item))}" for item in normalized)

    if mode == "codex-queue":
        # No environment fallback here: a rebound watcher's saved binding wins
        # over its old startup environment. A failed queue never types a prompt.
        bound = coordinator_wake({"wake": wake}, inherit=False)
        try:
            token = Path(bound["codex_token_file"]).read_text(encoding="utf-8").strip()
            if not token:
                raise OSError("coordinator token is empty")
            env = dict(os.environ, CREW_CODEX_SERVER_TOKEN=token)
            proc = subprocess.run([*codex_command(), "queue", "--remote", bound["codex_remote"],
                                   "--remote-auth-token-env", "CREW_CODEX_SERVER_TOKEN",
                                   "--thread", bound["codex_thread"], "--message", message],
                                  env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        except OSError as error:
            raise CrewError(f"codex queue could not connect: {error}. {kept}.") from error
        except subprocess.TimeoutExpired as error:
            raise CrewError(f"codex queue timed out after 60s. {kept}.") from error
        if proc.returncode:
            raise CrewError(f"codex queue failed: {proc.stderr.strip()[:300]}. {kept}.")
    else:
        me = next((a for a in agents if coordinator in (a.get("pane_id"), a.get("name"))), None)
        if me and me.get("agent_status") in ("working", "blocked"):
            return False  # hold until the coordinator is free; never type into a busy turn
        herdr("agent", "prompt", coordinator, message)

    # Delivery was acknowledged. Retire the outbox before recording diagnostics
    # so a failed log write does not resend the accepted notice.
    write_json(path, [])

    if wake.get("desktop_notification", True):
        try:
            last_text = normalized[-1].get("text", "")
            herdr("notification", "show", "StudentCrew", "--body", last_text[:200], "--sound", "done")
        except CrewError:
            pass

    for item in normalized:
        record_event(item)

    print(f"{time.strftime('%H:%M:%S')} woke coordinator:\n{message}", flush=True)
    return True


def finished(task: dict, *, now: float | None = None) -> None:
    fresh = report_is_fresh(task)
    title = task_title(task)
    if not fresh:
        task["phase"] = "no-report"
        notify(f"{title} ({agent_label(task['agent'])}) stopped without writing its report; it may be asking a "
               f"question in tab {task_tab(task)}.",
               task_id=task["id"], urgent=True, event="no-report", metadata=task_meta(task), now=now)
        return
    task["phase"] = "reported"
    task["reported_at"] = time.time() if now is None else now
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
            task["error"] = str(error)
            save(task)
            notify(f"{title}: review could not start.",
                   task_id=task["id"], urgent=True, event="error", error=str(error),
                   metadata=task_meta(task, error=str(error)), now=now)
        return
    if task.get("parent"):
        parent = load(task["parent"])
        parent["phase"] = "reviewed"
        parent["reviewed_at"] = task["reported_at"]
        save(parent)
        ptitle = task_title(parent)
        notify(f"{ptitle}: ready for review.",
               task_id=parent["id"], urgent=False, event="ready",
               metadata=task_meta(parent, reviewer=task["agent"]), now=now)
    else:
        notify(f"{title}: report ready.",
               task_id=task["id"], urgent=False, event="ready", metadata=task_meta(task), now=now)


_SURFACED: set[str] = set()  # problems already sent to the coordinator by this watcher


def tick(coordinator: str, cfg: dict, *, now: float | None = None) -> list[str]:
    """One watcher pass. A task that cannot be processed is reported once and
    skipped, so it never stops the healthy tasks; returns those problems."""
    agents = herdr("agent", "list").get("agents", [])
    by_name = {a.get("name"): a for a in agents if a.get("name")}
    tasks, bad = _scan_tasks()
    problems = []
    for name in bad:
        problems.append(f"state/tasks/{name} is unreadable")
        if name not in _SURFACED:
            _SURFACED.add(name)
            notify(f"Task file state/tasks/{name} is not valid task JSON; it was left as is and is skipped until fixed.",
                   urgent=True, event="error", now=now)
    for tid in [t["id"] for t in tasks]:
        try:
            with state_lock():
                _tick_task(tid, by_name, cfg, now=now)
        except (CrewError, OSError, ValueError, KeyError, TypeError) as error:
            problems.append(f"{tid}: {error!r}")
            print(f"{time.strftime('%H:%M:%S')} task {tid} skipped: {error!r}", file=sys.stderr, flush=True)
            try:
                t_obj = load(tid)
                t_obj["error"] = str(error)
                save(t_obj)
            except Exception:
                pass
            if f"task:{tid}" not in _SURFACED:
                _SURFACED.add(f"task:{tid}")
                title = task_title(tid)
                notify(f"{title}: task processing error; other tasks continue.",
                       task_id=tid, urgent=True, event="error", error=str(error),
                       metadata={"id": tid, "error": str(error)}, now=now)
    deliver(coordinator, agents, cfg, now=now)
    return problems


def _tick_task(tid: str, by_name: dict, cfg: dict, *, now: float | None = None) -> None:
    stale_after = cfg.get("stale_minutes", 90) * 60
    task = load(tid)  # reload: handling one task can update another (builder <-> reviewer)
    if task["phase"] not in ACTIVE:
        return
    if task["phase"] == "starting" and task.get("starter_pid") and process_alive(task["starter_pid"]):
        return
    info = by_name.get(task.get("name") or f"crew-{task['id']}")
    if info is None:
        if task["phase"] != "starting":
            task["phase"] = "exited"
            title = task_title(task)
            notify(f"{title} ({agent_label(task['agent'])}) exited or its tab was closed.",
                   task_id=task["id"], urgent=True, event="exited", metadata=task_meta(task), now=now)
            save(task)
        return
    state, seq = info.get("agent_status"), info.get("completion_seq")
    if state == "blocked":
        if task["notified"] != "blocked":
            task.update(phase="blocked", notified="blocked")
            title = task_title(task)
            notify(f"{title} ({agent_label(task['agent'])}) is waiting on an approval or question in tab {task_tab(task)}. "
                   "Ask the captain; don't answer it blindly.",
                   task_id=task["id"], urgent=True, event="blocked", metadata=task_meta(task), now=now)
    elif state == "working":
        task["phase"] = "working"
        task["report_wait_started"] = None
        if task["notified"] == "blocked":
            task["notified"] = None
        current_time = time.time() if now is None else now
        since = task.get("prompted_at") or task["created"]
        if current_time - since > stale_after and task["notified"] != "stale":
            task["notified"] = "stale"
            title = task_title(task)
            notify(f"{title} ({agent_label(task['agent'])}) has been working for {int((current_time - since) / 60)} minutes.",
                   task_id=task["id"], urgent=True, event="stale", metadata=task_meta(task), now=now)
    elif state in ("idle", "done"):
        if task["prompted_at"] is None:
            # Startup was stuck on a dialog the captain has now cleared; hand over the brief.
            prompt(task, kickoff(task))
            task = load(tid)
            state = "working"
        else:
            turn_ended = task["prev"] in ("working", "blocked") or (seq is not None and seq != task["seq"])
            current_time = time.time() if now is None else now
            never_started = task["prev"] == "prompted" and current_time - task["prompted_at"] > cfg.get("stall_seconds", 120)
            if report_is_fresh(task):
                finished(task, now=now)
            elif turn_ended or never_started or task["phase"] in ("waiting-report", "no-report"):
                # Runtime "idle" can be a background tool waiting, not the end of
                # the task. The final report is the completion contract.
                if task.get("report_wait_started") is None:
                    task["report_wait_started"] = current_time
                waited = current_time - task["report_wait_started"]
                if never_started or waited >= cfg.get("report_grace_seconds", 120):
                    if task["phase"] != "no-report":
                        task["phase"] = "no-report"
                        title = task_title(task)
                        notify(f"{title} ({agent_label(task['agent'])}) has no final report after waiting; inspect tab {task_tab(task)}.",
                               task_id=tid, urgent=True, event="no-report", metadata=task_meta(task), now=now)
                else:
                    task["phase"] = "waiting-report"
            elif task["prev"] == "prompted":
                state = "prompted"  # keep waiting for the turn to start
    task["prev"], task["seq"] = state, seq
    save(task)


def watch(coordinator: str, *, once=False) -> None:
    require_herdr()
    with state_lock("watcher", timeout=0):
        _watch(coordinator, once=once)


def _watch(coordinator: str, *, once: bool) -> None:
    other = watcher_pid()
    if other and other != os.getpid():
        raise CrewError(f"A watcher is already running (pid {other}).")
    cfg = config()
    wake = coordinator_wake(cfg, thread=os.environ.get("CREW_WATCH_CODEX_THREAD"))
    write_json(state_dir() / "watch.json", {"pid": os.getpid(), "coordinator": coordinator,
                                          "wake": wake, "started": time.time()})
    print(f"watching for coordinator {coordinator} every {cfg.get('poll_seconds', 5)}s (Ctrl-C to stop)", flush=True)
    try:
        while True:
            target = _state("watch.json", {})
            cfg["wake"] = target.get("wake", wake)
            if target.get("pid") == os.getpid() and target.get("coordinator") not in (None, coordinator):
                coordinator = target["coordinator"]  # `crew rebind` moved us
                print(f"{time.strftime('%H:%M:%S')} rebound to coordinator {coordinator}", flush=True)
            error = None
            try:
                problems = tick(coordinator, cfg)
                error = "; ".join(problems)[:300] or None
            except CrewError as exc:
                error = str(exc)
                print(f"{time.strftime('%H:%M:%S')} {error}", file=sys.stderr, flush=True)
            except Exception as exc:  # keep supervising, but loudly: this is a bug or an unexpected state
                error = f"unexpected {type(exc).__name__}: {exc}"
                traceback.print_exc()
            try:
                write_json(state_dir() / "watch-health.json", {"pid": os.getpid(), "at": time.time(), "error": error})
            except OSError:
                pass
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
    s.add_argument("--base", default="HEAD", help="commit to start from (default: the repo's HEAD)")
    s.add_argument("--target", help="branch an approved merge goes into (default: the --base branch, if it is one)")
    s.add_argument("--no-review", action="store_true", help="skip the automatic AGY review of a build")
    s.add_argument("--computer-app", action="append", default=[], metavar="BUNDLE_ID",
                   help="allow native Mac Computer Use for this AGY test; repeat for each app")
    m = sub.add_parser("send", help="message a worker (follow-up, fix request, answer)")
    m.add_argument("id")
    m.add_argument("text")
    sub.add_parser("status", help="list open tasks (no model calls)")
    s = sub.add_parser("summary", help="catch up on work, decisions and recent completions (no model calls)")
    s.add_argument("--hours", type=int, default=24, help="recent activity window; all open tasks still appear")
    s.add_argument("--limit", type=int, default=10, help="maximum tasks shown per section")
    r = sub.add_parser("report", help="print a task's report, its review, and diff stat")
    r.add_argument("id")
    d = sub.add_parser("done", help="close tabs and remove the worktree; keeps the branch")
    d.add_argument("id")
    d.add_argument("--force", action="store_true")
    d.add_argument("--delete-branch", action="store_true")
    w = sub.add_parser("watch", help="run the event watcher (crew spawn starts it for you)")
    w.add_argument("--coordinator", default=os.environ.get("HERDR_PANE_ID"))
    w.add_argument("--once", action="store_true")
    g = sub.add_parser("merge", help="after captain approval: merge crew/<id> into its recorded target, safely")
    g.add_argument("id")
    g.add_argument("--into", help="target branch, only for tasks without a recorded one")
    b = sub.add_parser("rebind", help="point the running watcher at the current coordinator")
    b.add_argument("--coordinator", help="pane id (another pane is allowed only for legacy Herdr delivery)")
    sub.add_parser("doctor", help="check installed tools and config")
    m = sub.add_parser("models", help="show or change worker models and effort for future launches")
    m.add_argument("--agent", help="Kiro or AGY profile to show or update")
    m.add_argument("--model", help="provider model ID")
    m.add_argument("--effort", choices=(*EFFORTS, "default"), help="reasoning effort, or omit the launch effort flag")
    m.add_argument("--quota-group", help="exact AGY group from crew quota when changing model families")
    m.add_argument("--reset", action="store_true", help="remove this profile's model override")
    q = sub.add_parser("quota", help="read Kiro/AGY allowances without model calls")
    q.add_argument("--agent", choices=("kiro", "agy"))
    q.add_argument("--refresh", action="store_true")
    q.add_argument("--json", action="store_true")
    sub.add_parser("archives", help="show bounded report archive storage")
    c = sub.add_parser("computer", help="LCU-backed macOS Computer Use for AGY")
    c.add_argument("action", choices=("doctor", "serve"))
    c.add_argument("--allow-app", action="append", default=[])
    c.add_argument("--max-calls", type=int, default=1000)
    c.add_argument("--max-seconds", type=int, default=28800)
    return root


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "spawn":
            text = Path(args.task_file).read_text(encoding="utf-8") if args.task_file else args.task
            task = spawn(args.id, args.agent, args.repo, args.kind, text, base=args.base, target=args.target,
                         review=False if args.no_review else None, computer_apps=args.computer_app)
            note = " (startup is waiting on a dialog; the watcher will tell you)" if task["phase"] == "blocked" else ""
            print(f"{task['id']}: {task['agent']} {task['kind']} started in tab {task_tab(task)}{note}\n"
                  f"project {where(task)} · worktree {task['worktree']} · branch {task['branch']}")
            bound = _state("watch.json", {}).get("coordinator")
            if watcher_pid() and bound != os.environ.get("HERDR_PANE_ID"):
                print(f"note: the running watcher wakes pane {bound}, not this one. If this pane is the "
                      "coordinator now, run `crew rebind`.")
            print("End your turn now; the watcher messages you when it finishes.")
            if task.get("quota", {}).get("status") == "unknown":
                print("note: " + quota.describe(task["quota"]))
        elif args.command == "send":
            send(args.id, args.text)
            print(f"sent to {args.id}")
        elif args.command == "status":
            print(status())
        elif args.command == "summary":
            print(summary(hours=args.hours, limit=args.limit))
        elif args.command == "report":
            print(report(args.id))
        elif args.command == "done":
            print(done(args.id, force=args.force, delete_branch=args.delete_branch))
        elif args.command == "watch":
            if not args.coordinator:
                raise CrewError("Pass --coordinator <pane id or agent name>.")
            watch(args.coordinator, once=args.once)
        elif args.command == "merge":
            print(merge(args.id, into=args.into))
        elif args.command == "rebind":
            print(rebind(args.coordinator))
        elif args.command == "doctor":
            print(doctor())
        elif args.command == "models":
            changes = (args.model, args.effort, args.quota_group)
            if args.reset and any(value is not None for value in changes):
                raise CrewError("--reset cannot be used with model settings")
            if args.reset or any(value is not None for value in changes):
                if not args.agent:
                    raise CrewError("Pass --agent to change model settings")
                set_model(args.agent, model=args.model, effort=args.effort,
                          quota_group=args.quota_group, reset=args.reset)
            print(model_settings(args.agent))
        elif args.command == "quota":
            results = [quota.read(provider, state_dir(), refresh=args.refresh,
                                  ttl=config().get("quota", {}).get("cache_seconds", 60))
                       for provider in ([args.agent] if args.agent else ["kiro", "agy"])]
            print(json.dumps(results, indent=2) if args.json else "\n".join(quota.describe(result) for result in results))
        elif args.command == "archives":
            maximum = config().get("archive", {}).get("max_bytes", 128 * 1024 * 1024)
            print(f"{archive.usage(state_dir() / 'archives'):,} / {maximum:,} bytes; brief/report text only. Nothing is auto-deleted.")
        elif args.command == "computer":
            from . import computer
            if args.action == "doctor":
                print(computer.doctor())
            else:
                computer.serve(args.allow_app, max_calls=args.max_calls, max_seconds=args.max_seconds)
        return 0
    except (CrewError, OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"crew: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
