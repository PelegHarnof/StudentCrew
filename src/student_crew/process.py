from __future__ import annotations

from dataclasses import asdict, dataclass
import os
from pathlib import Path
import signal
import subprocess
import time

from .errors import CrewError
from .storage import file_digest, private_dir, utc_now


@dataclass
class CommandResult:
    argv: list[str]
    started_at: str
    finished_at: str
    elapsed_s: float
    exit_code: int | None
    timed_out: bool
    cancelled: bool
    orphaned_children: bool
    stdout: str
    stderr: str
    stdout_sha256: str
    stderr_sha256: str

    def as_dict(self):
        return asdict(self)


def run_command(argv, *, cwd, log_dir, timeout_s, stdin=None):
    if not argv or not all(isinstance(item, str) and "\0" not in item for item in argv):
        raise CrewError("Command must be a non-empty argument array")
    if not 0 < timeout_s <= 21600:
        raise CrewError("Command deadline must be between 0 and 21600 seconds")
    log_dir = private_dir(log_dir)
    stdout_path, stderr_path = log_dir / "stdout.log", log_dir / "stderr.log"
    started_at, started = utc_now(), time.monotonic()
    timed_out = cancelled = orphaned_children = False
    with stdout_path.open("xb") as stdout, stderr_path.open("xb") as stderr:
        os.chmod(stdout_path, 0o600)
        os.chmod(stderr_path, 0o600)
        try:
            environment = os.environ.copy()
            # A fresh prefix also bypasses existing project __pycache__ reads.
            # -B alone only disables writes and can still read a stale .pyc.
            environment["PYTHONPYCACHEPREFIX"] = str(log_dir / "python-cache")
            environment["PYTHONDONTWRITEBYTECODE"] = "1"
            process = subprocess.Popen(
                argv, cwd=Path(cwd), stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                stdout=stdout, stderr=stderr, start_new_session=True, env=environment,
            )
        except OSError as error:
            raise CrewError(f"Could not start executable {argv[0]!r}: {error.strerror}") from error
        try:
            process.communicate(input=stdin.encode() if stdin is not None else None, timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            _stop_group(process)
        except KeyboardInterrupt:
            cancelled = True
            _stop_group(process)
        else:
            if _group_may_exist(process.pid):
                orphaned_children = True
                _stop_group(process)
    return CommandResult(
        list(argv), started_at, utc_now(), round(time.monotonic() - started, 6),
        process.returncode, timed_out, cancelled, orphaned_children, str(stdout_path), str(stderr_path),
        file_digest(stdout_path), file_digest(stderr_path),
    )


def _group_may_exist(group):
    try:
        os.killpg(group, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        # Lack of permission cannot establish that the group has stopped.
        return True
    return True


def _stop_group(process):
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        process.wait()
        return
    except PermissionError as error:
        raise CrewError("Command cleanup is unconfirmed: permission denied sending SIGTERM") from error
    # Waiting on an already-exited leader returns immediately. Give its children
    # their own bounded grace period instead of racing a second signal against exit.
    deadline = time.monotonic() + 0.5
    while time.monotonic() < deadline:
        process.poll()
        if not _group_may_exist(process.pid):
            process.wait()
            return
        time.sleep(0.01)
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except PermissionError as error:
        raise CrewError("Command cleanup is unconfirmed: permission denied sending SIGKILL") from error
    try:
        process.wait(timeout=0.5)
    except subprocess.TimeoutExpired as error:
        raise CrewError("Command cleanup is unconfirmed: process did not exit after SIGKILL") from error
