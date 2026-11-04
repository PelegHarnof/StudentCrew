"""Launch a coordinator and its own authenticated local Codex app server."""
from __future__ import annotations

import os
from pathlib import Path
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time


def codex_command() -> list[str]:
    executable = shutil.which("codex")
    if not executable:
        raise OSError("codex is not on PATH")
    if Path(executable).suffix.lower() not in (".cmd", ".bat"):
        return [executable]
    # Run npm's JS entrypoint directly: cmd.exe must never interpret report text.
    entry = Path(executable).parent / "node_modules" / "@openai" / "codex" / "bin" / "codex.js"
    local_node = Path(executable).with_name("node.exe")
    node = str(local_node) if local_node.is_file() else shutil.which("node")
    if not node or not entry.is_file():
        raise OSError("unsupported Codex batch wrapper; use a native or standard npm installation")
    return [node, str(entry)]


def _stop(process: subprocess.Popen | None) -> None:
    if process is not None and process.poll() is None:
        try:
            process.terminate()
        except OSError:
            if process.poll() is not None:
                return
            raise
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def launch(args: list[str]) -> int:
    if os.environ.get("HERDR_ENV") != "1" or not os.environ.get("HERDR_PANE_ID"):
        raise ValueError("Run this from a shell pane inside Herdr.")
    if any(arg == "--no-daemon" or arg.startswith("--remote") for arg in args):
        raise ValueError("StudentCrew manages its own local Codex connection; omit --remote and --no-daemon.")
    command = codex_command()
    env = dict(os.environ, STUDENTCREW_ROLE="coordinator")
    env.pop("CODEX_THREAD_ID", None)  # the new session supplies its own ID to tools
    env.pop("CREW_CODEX_SERVER_TOKEN", None)
    # A separate server inherits this Herdr pane's environment, without borrowing
    # another Codex chat's daemon. Its random token never appears in argv/state.
    with tempfile.TemporaryDirectory(prefix="studentcrew-coordinator-") as directory:
        token_file = Path(directory) / "token"
        token = secrets.token_urlsafe(32)
        fd = os.open(token_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(token)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        remote = f"ws://127.0.0.1:{port}"
        env.update(CREW_CODEX_REMOTE=remote, CREW_CODEX_TOKEN_FILE=str(token_file))
        server = ui = None
        try:
            with (Path(directory) / "server.log").open("w", encoding="utf-8") as log:
                options = {"start_new_session": True} if os.name != "nt" else {
                    "creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
                server = subprocess.Popen(
                    [*command, "app-server", "--listen", remote, "--ws-auth", "capability-token",
                     "--ws-token-file", str(token_file)],
                    env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, **options)
                deadline = time.monotonic() + 30
                while True:
                    if server.poll() is not None:
                        raise OSError("Codex app server exited before it was ready; check your Codex installation.")
                    try:
                        with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                            break
                    except OSError:
                        if time.monotonic() >= deadline:
                            raise OSError("Timed out starting the local Codex app server.") from None
                        time.sleep(0.05)
                ui_env = dict(env, CREW_CODEX_SERVER_TOKEN=token)
                ui = subprocess.Popen(
                    [*command, "--remote", remote, "--remote-auth-token-env", "CREW_CODEX_SERVER_TOKEN", *args],
                    env=ui_env)
                while True:
                    try:
                        return ui.wait()
                    except KeyboardInterrupt:
                        # Ctrl-C belongs to the interactive Codex UI. It can cancel
                        # a turn without tearing down the coordinator's server.
                        continue
        finally:
            try:
                _stop(ui)
            finally:
                _stop(server)


def main(argv=None) -> int:
    def terminate(signum, frame):
        raise SystemExit(128 + signum)
    previous = signal.signal(signal.SIGTERM, terminate)
    try:
        return launch(list(sys.argv[1:] if argv is None else argv))
    except (OSError, ValueError) as error:
        print(f"StudentCrew: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    finally:
        signal.signal(signal.SIGTERM, previous)
