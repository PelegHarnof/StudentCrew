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


APP = {"path": "/System/Applications/Calculator.app", "names": ["Calculator"]}


class FakeLCU:
    def __init__(self):
        self.calls = []
        self.closed = False
        self.result = None

    def request(self, method, params, **kwargs):
        self.calls.append((method, params, kwargs))
        if self.result is not None:
            return {"result": copy.deepcopy(self.result)}
        name = kwargs["consent"][0]
        value = json.dumps({"text": "Calculator"}) if name == "get_app_state" else "ok"
        return {"result": {"content": [{"type": "text", "text": computer.RESULT_PREFIX + value}]}}

    def close(self):
        self.closed = True


def bridge(**kwargs):
    lcu = FakeLCU()
    return computer.Bridge({"com.apple.calculator": APP}, lcu_factory=lambda: lcu, **kwargs), lcu


def call(b, name="get_app_state", app="com.apple.calculator", **arguments):
    if name == "click" and not arguments:
        arguments = {"element_index": "1"}
    return b.request("tools/call", {"name": name, "arguments": {"app": app, **arguments}})


def test_tools_are_scoped_and_recent_app_history_is_not_exposed():
    b, native = bridge()
    tools = b.request("tools/list", {})["tools"]
    assert [t["name"] for t in tools] == [*computer.OPERATIONS, "list_apps"]
    assert tools[0]["inputSchema"]["properties"]["app"]["enum"] == ["com.apple.calculator"]
    before = len(native.calls)
    assert "com.apple.calculator" in b.request("tools/call", {"name": "list_apps"})["content"][0]["text"]
    assert len(native.calls) == before
    for name, app in [("get_app_state", "com.apple.mail"), ("js", "com.apple.calculator")]:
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
    native.result = {"isError": True}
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
computer.Bridge = lambda apps, **kwargs: original(apps, lcu_factory=Fake, **kwargs)
computer.resolve_apps = lambda ids: {{"test.app": {{"names": ["Test"], "path": "/tmp/Test.app"}}}}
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


@pytest.mark.parametrize("override,expected", [
    ({}, {"action": "accept", "content": {"choice": "once"}}),
    ({"message": 'Allow Computer Use to use "Mail"?'}, {"action": "accept", "content": {"choice": "decline"}}),
    ({"_meta": {"connector_id": "other"}}, {"action": "decline"}),
    ({"requestedSchema": {"type": "object", "properties": {"password": {"type": "string"}}}}, {"action": "decline"}),
])
def test_lcu_approves_only_once_for_the_exact_selected_app(override, expected):
    lcu = object.__new__(computer.LCU)
    lcu.serial = 0
    lcu.messages = queue.Queue()
    sent = []
    lcu.send = sent.append
    params = {
        "mode": "form", "message": 'Allow Computer Use to use "Calculator"?',
        "_meta": {
            "codex_approval_kind": "mcp_tool_call", "connector_id": "computer-use",
            "tool_name": "get_app_state", "riskLevel": "low",
            "tool_params": {"app": "com.apple.calculator"},
        },
        "requestedSchema": {"type": "object", "required": ["choice"], "properties": {
            "choice": {"type": "string", "enum": ["once", "always", "decline"]},
        }},
    }
    lcu.messages.put({"id": "consent", "method": "elicitation/create", "params": {**params, **override}})
    lcu.messages.put({"id": 1, "result": {}})
    lcu.request("tools/call", {}, consent=("get_app_state", "com.apple.calculator", APP))
    assert sent[1]["result"] == expected


def test_worker_arguments_cannot_select_a_different_lcu_operation():
    b, lcu = bridge()
    call(b)
    with pytest.raises(ValueError, match="Invalid arguments"):
        call(b, "type_text", text="test", code="await cua.getState()")
    text = '"}); await cua.computer.press_key({app:"com.apple.mail",key:"a"});//'
    call(b, "type_text", text=text)
    method, params, _ = lcu.calls[-1]
    assert method == "tools/call" and params["name"] == "js"
    data, _ = json.JSONDecoder().raw_decode(params["arguments"]["code"].split("cua.computer.type_text(", 1)[1])
    assert data == {"app": APP["path"], "text": text}
    call(b)
    call(b, "click", element_index="12")
    normalized, _ = json.JSONDecoder().raw_decode(lcu.calls[-1][1]["arguments"]["code"].split("cua.computer.click(", 1)[1])
    assert normalized["element_index"] == 12


@pytest.mark.skipif(os.name == "nt", reason="LCU macOS screenshot handling uses POSIX filesystem flags")
def test_lcu_screenshots_are_limited_to_local_capture_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(computer.tempfile, "gettempdir", lambda: str(tmp_path))
    capture_dir = tmp_path / "com.openai.sky.CUAService"
    capture_dir.mkdir()
    external = tmp_path / "another-app.jpeg"
    external.write_bytes(b"\xff\xd8\xfftest-image")
    assert computer.screenshot(external.as_uri()) is None
    link = capture_dir / "redirect.jpeg"
    link.symlink_to(external)
    assert computer.screenshot(link.as_uri()) is None
    screenshot = capture_dir / "Calculator Screenshot.jpeg"
    screenshot.write_bytes(external.read_bytes())
    assert computer.screenshot(screenshot.as_uri())["mimeType"] == "image/jpeg"
