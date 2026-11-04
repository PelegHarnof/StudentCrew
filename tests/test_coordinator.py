"""Coordinator transport checks using a fake Codex, without agents or accounts."""
import json
import os
from pathlib import Path
import sys
import textwrap

import pytest

from student_crew import coordinator, crew


def test_coordinator_rejects_outside_herdr_and_connection_overrides(monkeypatch):
    monkeypatch.delenv("HERDR_ENV", raising=False)
    with pytest.raises(ValueError, match="inside Herdr"):
        coordinator.launch([])
    monkeypatch.setenv("HERDR_ENV", "1")
    monkeypatch.setenv("HERDR_PANE_ID", "w1:p1")
    for arg in ("--remote=ws://elsewhere", "--no-daemon"):
        with pytest.raises(ValueError, match="manages its own"):
            coordinator.launch([arg])


def test_coordinator_owns_local_server_environment_and_cleanup(tmp_path, monkeypatch):
    fake = tmp_path / "fake_codex.py"
    fake.write_text(textwrap.dedent('''
        import json, os, pathlib, socket, sys
        from urllib.parse import urlsplit
        root = pathlib.Path(os.environ["CREW_LAUNCH_CAPTURE"])
        args = sys.argv[1:]
        if args[0] == "app-server":
            endpoint = urlsplit(args[args.index("--listen") + 1])
            sock = socket.socket()
            sock.bind((endpoint.hostname, endpoint.port))
            sock.listen()
            (root / "server.json").write_text(json.dumps({"pid": os.getpid(), "args": args,
                "pane": os.environ.get("HERDR_PANE_ID"), "role": os.environ.get("STUDENTCREW_ROLE")}))
            while True:
                conn, _ = sock.accept()
                conn.close()
        else:
            token_file = pathlib.Path(os.environ["CREW_CODEX_TOKEN_FILE"])
            (root / "ui.json").write_text(json.dumps({"args": args, "token_file": str(token_file),
                "authenticated": token_file.read_text() == os.environ["CREW_CODEX_SERVER_TOKEN"],
                "pane": os.environ.get("HERDR_PANE_ID"), "role": os.environ.get("STUDENTCREW_ROLE"),
                "stale_thread": os.environ.get("CODEX_THREAD_ID"), "cwd": os.getcwd()}))
            sys.exit(7)
    '''))
    monkeypatch.setattr(coordinator, "codex_command", lambda: [sys.executable, str(fake)])
    monkeypatch.setenv("CREW_LAUNCH_CAPTURE", str(tmp_path))
    monkeypatch.setenv("HERDR_ENV", "1")
    monkeypatch.setenv("HERDR_PANE_ID", "w1:p1")
    monkeypatch.setenv("CODEX_THREAD_ID", "old-chat")
    assert coordinator.launch(["resume", "a-session-name"]) == 7
    server = json.loads((tmp_path / "server.json").read_text())
    ui = json.loads((tmp_path / "ui.json").read_text())
    assert server["pane"] == ui["pane"] == "w1:p1"
    assert server["role"] == ui["role"] == "coordinator"
    assert ui["authenticated"] and ui["stale_thread"] is None
    assert ui["args"][-2:] == ["resume", "a-session-name"]
    assert ui["args"][1] == server["args"][2]
    assert ui["cwd"] == os.getcwd()
    assert not crew.process_alive(server["pid"])
    assert not Path(ui["token_file"]).exists()


def test_coordinator_cleans_up_when_server_fails(tmp_path, monkeypatch):
    fake = tmp_path / "failed_server.py"
    fake.write_text("import sys; sys.exit(9)\n")
    monkeypatch.setattr(coordinator, "codex_command", lambda: [sys.executable, str(fake)])
    monkeypatch.setenv("HERDR_ENV", "1")
    monkeypatch.setenv("HERDR_PANE_ID", "w1:p1")
    with pytest.raises(OSError, match="before it was ready"):
        coordinator.launch([])
