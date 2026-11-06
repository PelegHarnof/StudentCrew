import copy
import json
import os
from pathlib import Path
import plistlib
import queue
import subprocess
import sys
import time

import pytest

from student_crew import computer


class FakeNative:
    def __init__(self):
        self.calls = []
        self.closed = False
        self.result = {"content": [{"type": "text", "text": "ok"}]}
    def request(self, method, params, **kwargs):
        self.calls.append((method, params, kwargs))
        if method == "tools/list":
            return {"result": {"tools": [{"name": name, "inputSchema": {"properties": {"app": {"type": "string"}}}}
                                        for name in ["get_app_state", "click", "list_apps", "future_unscoped_tool"]]}}
        return {"result": copy.deepcopy(self.result)}
    def close(self): self.closed = True


def bridge(**kwargs):
    native = FakeNative()
    return computer.Bridge({"com.apple.calculator": {"names": ["Calculator"]}}, native_factory=lambda: native, **kwargs), native


def call(b, name="get_app_state", app="com.apple.calculator"):
    return b.request("tools/call", {"name": name, "arguments": {"app": app}})


def test_tools_are_scoped_and_recent_app_history_is_not_exposed():
    b, native = bridge()
    tools = b.request("tools/list", {})["tools"]
    assert [t["name"] for t in tools] == ["get_app_state", "click", "list_apps"]
    assert tools[0]["inputSchema"]["properties"]["app"]["enum"] == ["com.apple.calculator"]
    before = len(native.calls)
    assert "com.apple.calculator" in b.request("tools/call", {"name": "list_apps"})["content"][0]["text"]
    assert len(native.calls) == before
    for name, app in [("get_app_state", "com.apple.mail"), ("future_unscoped_tool", "com.apple.calculator")]:
        with pytest.raises(ValueError, match="scope"):
            call(b, name, app)


def test_actions_need_fresh_state_and_budgets_release_controller():
    b, native = bridge(max_calls=3)
    with pytest.raises(ValueError, match="get_app_state"):
        call(b, "click")
    call(b); call(b, "click")
    with pytest.raises(ValueError, match="get_app_state"):
        call(b, "click")
    call(b)
    with pytest.raises(ValueError, match="budget"):
        call(b, "click")
    assert native.closed


def test_idle_release_and_explicit_stop_are_honored():
    b, native = bridge()
    call(b)
    b.last_used -= 61; b.idle()
    assert native.closed and not b.observed
    native.result = {"content": [{"type": "text", "text": "App session explicitly stopped by the user for this turn"}]}
    call(b)
    with pytest.raises(ValueError, match="stopped"):
        call(b)


def test_timeout_does_not_retry_an_action():
    b, native = bridge()
    call(b)
    def fail(*args, **kwargs):
        raise ValueError("native disconnected")
    native.request = fail
    with pytest.raises(ValueError, match="disconnected"):
        call(b, "click")
    assert native.closed


def test_failed_state_refresh_cannot_authorize_an_action():
    b, native = bridge()
    call(b)
    native.result["isError"] = True
    call(b)
    with pytest.raises(ValueError, match="get_app_state"):
        call(b, "click")


def test_locked_mac_response_cannot_authorize_an_action():
    b, native = bridge()
    call(b)
    native.result = {"content": [{"type": "text", "text": "The Mac is locked and this Computer Use request "
                                  "cannot be associated with a ChatGPT thread. Ask the user to unlock the Mac manually before continuing."}]}
    assert call(b)["isError"] is True
    with pytest.raises(ValueError, match="get_app_state"):
        call(b, "click")


def test_running_build_is_resolved_when_spotlight_cannot_find_it(tmp_path, monkeypatch):
    app = tmp_path / "Unindexed Build.app"
    (app / "Contents").mkdir(parents=True)
    (app / "Contents/Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": "org.example.dev", "CFBundleName": "Dev Build"}))
    monkeypatch.setattr(computer.sys, "platform", "darwin")

    def run(command, **kwargs):
        output = json.dumps([str(app)]) if command[0] == "/usr/bin/osascript" else ""
        return subprocess.CompletedProcess(command, 0, stdout=output)

    monkeypatch.setattr(computer.subprocess, "run", run)
    resolved = computer.resolve_apps(["org.example.dev"])["org.example.dev"]
    assert resolved["path"] == str(app.resolve())
    assert "Dev Build" in resolved["names"]


def test_localized_app_name_is_resolved_from_verified_bundle(tmp_path, monkeypatch):
    from types import SimpleNamespace
    app = tmp_path / "DeviceHub.app"
    (app / "Contents/Resources/en.lproj").mkdir(parents=True)
    (app / "Contents/Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": "com.apple.dt.Devices", "CFBundleName": "DeviceHub"}))
    (app / "Contents/Resources/en.lproj/InfoPlist.strings").write_text('"CFBundleDisplayName" = "Device Hub";')
    monkeypatch.setattr(computer.sys, "platform", "darwin")
    monkeypatch.setattr(computer.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=str(app)))
    assert "Device Hub" in computer.resolve_apps(["com.apple.dt.Devices"])["com.apple.dt.Devices"]["names"]


@pytest.mark.skipif(os.name == "nt", reason="Native Mac bridge uses POSIX process signals")
def test_serve_releases_controller_on_termination(tmp_path):
    script = tmp_path / "bridge.py"
    marker = tmp_path / "released"
    script.write_text(f'''import sys, pathlib
sys.path.insert(0, {str(Path(computer.__file__).resolve().parents[1])!r})
from student_crew import computer
class Fake:
 def request(self, *a, **k): return {{"result": {{"content": []}}}}
 def close(self): pathlib.Path({str(marker)!r}).write_text("released")
original = computer.Bridge
computer.Bridge = lambda apps, **kwargs: original(apps, native_factory=Fake, **kwargs)
computer.resolve_apps = lambda ids: {{"test.app": {{"names": ["Test"]}}}}
computer.serve(["test.app"])
''')
    process = subprocess.Popen([sys.executable, str(script)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        process.stdin.write(json.dumps({"id": 1, "method": "tools/call", "params": {"name": "get_app_state", "arguments": {"app": "test.app"}}}) + "\n")
        process.stdin.flush()
        assert json.loads(process.stdout.readline())["id"] == 1
        process.terminate(); process.wait(timeout=5)
        assert marker.read_text() == "released"
    finally:
        if process.poll() is None:
            process.kill(); process.wait()
        process.stdin.close(); process.stdout.close()


@pytest.mark.parametrize("message,properties,expected", [
    ("Allow ChatGPT to use Calculator?", {}, "accept"),
    ("Allow ChatGPT to use Mail?", {}, "decline"),
    ("Allow ChatGPT to use Calculator?", {"password": {"type": "string"}}, "decline"),
    ("Enable Accessibility access in System Settings", {}, "decline")])
def test_native_consent_accepts_only_exact_authorized_app(message, properties, expected):
    native = object.__new__(computer.Native)
    native.serial = 0; native.messages = queue.Queue()
    sent = []; native.send = sent.append
    native.messages.put({"id": "consent", "method": "elicitation/create", "params": {
        "message": message, "requestedSchema": {"type": "object", "properties": properties}}})
    native.messages.put({"id": 1, "result": {}})
    native.request("tools/call", {}, consent_names=["Calculator"])
    assert sent[1]["result"]["action"] == expected
