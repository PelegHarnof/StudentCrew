"""App-scoped MCP adapter for the installed native macOS Computer Use client.

The signed-launcher interoperability technique comes from
songkeys/claude-codex-computer-use (MIT). No model is launched here.
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import plistlib
import queue
import re
import signal
import subprocess
import sys
import threading
import time

TOOLS = {"get_app_state", "click", "perform_secondary_action", "set_value", "select_text",
         "scroll", "drag", "press_key", "type_text"}
RUNNING_APP_PATHS = """
ObjC.import("AppKit");
function run(argv) {
    const apps = $.NSRunningApplication.runningApplicationsWithBundleIdentifier(argv[0]);
    const paths = [];
    for (let i = 0; i < apps.count; i++) {
        const url = apps.objectAtIndex(i).bundleURL;
        if (!url.isNil()) paths.push(ObjC.unwrap(url.path));
    }
    return JSON.stringify(paths);
}
"""


def paths():
    if sys.platform != "darwin":
        raise ValueError("Native Computer Use requires macOS")
    client = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / (
        "computer-use/Codex Computer Use.app/Contents/SharedSupport/"
        "SkyComputerUseClient.app/Contents/MacOS/SkyComputerUseClient")
    launchers = []
    for name in ("ChatGPT.app", "Codex.app"):
        resources = Path("/Applications") / name / "Contents/Resources"
        package = resources / "codex-cli"
        try:
            entry = json.loads((package / "codex-package.json").read_text())["entrypoint"]
            candidate = (package / entry).resolve()
            if candidate.is_relative_to(resources.resolve()):
                launchers.append(candidate)
        except (OSError, ValueError, KeyError, TypeError):
            pass
        launchers.append(resources / "codex")
    launcher = next((p for p in launchers if p.is_file() and os.access(p, os.X_OK)), None)
    if not client.is_file() or not os.access(client, os.X_OK) or launcher is None:
        raise ValueError("Enable Computer Use in the ChatGPT desktop app first. The native client or signed launcher is missing.")
    return launcher, client


def running_app_paths(bundle_id):
    """Ask AppKit for running builds, which may be outside Spotlight's index."""
    try:
        result = subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-e", RUNNING_APP_PATHS, bundle_id],
                                capture_output=True, text=True, timeout=5, check=True)
        return [Path(path) for path in json.loads(result.stdout)]
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        return []


def resolve_apps(bundle_ids):
    if not bundle_ids:
        raise ValueError("Select at least one app with --allow-app / --computer-app BUNDLE_ID")
    if sys.platform != "darwin":
        raise ValueError("Native Computer Use requires macOS")
    result = {}
    for bundle_id in dict.fromkeys(bundle_ids):
        if not re.fullmatch(r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", bundle_id):
            raise ValueError("Computer app must be an exact bundle identifier")
        candidates = running_app_paths(bundle_id)
        try:
            matches = subprocess.run(["mdfind", f"kMDItemCFBundleIdentifier == '{bundle_id}'"],
                                     capture_output=True, text=True, timeout=5, check=True).stdout.splitlines()
        except (OSError, subprocess.SubprocessError):
            matches = []
        candidates.extend(Path(path) for path in matches if path.endswith(".app"))
        # System apps may be missing from Spotlight too.
        for root in (Path("/System/Applications"), Path("/Applications")):
            candidates.extend(root.glob("*.app"))
            candidates.extend(root.glob("Utilities/*.app"))
        for root in (Path("/Applications/Xcode.app/Contents/Applications"),
                     Path("/Applications/Xcode.app/Contents/Developer/Applications")):
            candidates.extend(root.glob("*.app"))
        for app in candidates:
            try:
                data = plistlib.loads((app / "Contents/Info.plist").read_bytes())
                if data.get("CFBundleIdentifier") == bundle_id:
                    names = {data.get("CFBundleDisplayName"), data.get("CFBundleName"), app.stem}
                    # Apple's helper may be DeviceHub.app / CFBundleName
                    # DeviceHub, but its localized consent says "Device Hub".
                    for strings in (app / "Contents/Resources").glob("*.lproj/InfoPlist.strings"):
                        try:
                            raw = strings.read_bytes()
                            if len(raw) > 65536:
                                continue
                            try:
                                localized = plistlib.loads(raw)
                                names.update(localized.get(key) for key in ("CFBundleName", "CFBundleDisplayName"))
                            except plistlib.InvalidFileException:
                                text = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8")
                                names.update(re.findall(r'"CFBundle(?:DisplayName|Name)"\s*=\s*"([^"\\]+)"\s*;', text))
                        except (OSError, ValueError, UnicodeError):
                            continue
                    result[bundle_id] = {"path": str(app.resolve()), "names": sorted(n for n in names if isinstance(n, str) and n)}
                    break
            except (OSError, ValueError):
                continue
        if bundle_id not in result:
            raise ValueError(f"App not found: {bundle_id}; install it before dispatch")
    return result


def settings(bundle_ids):
    """MCP config for an extra task-local workspace (not AGY --settings)."""
    paths()
    resolve_apps(bundle_ids)
    entry = Path(__file__).resolve().parents[2] / "bin/crew.py"
    args = [str(entry), "computer", "serve"]
    for app in dict.fromkeys(bundle_ids):
        args.extend(["--allow-app", app])
    return {"mcpServers": {"studentcrew-computer": {"command": sys.executable, "args": args}}}


def workspace(crew_dir, config):
    """Create the adapter config inside a verified .crew directory."""
    directory = crew_dir / "computer"
    try:
        directory.mkdir(mode=0o700)
    except FileExistsError:
        raise FileExistsError(f"Computer Use needs a fresh directory at {directory}") from None
    agents = directory / ".agents"
    agents.mkdir(mode=0o700)
    with (agents / "mcp_config.json").open("x", encoding="utf-8") as handle:
        json.dump(config, handle)
    return directory


class Native:
    def __init__(self):
        launcher, client = paths()
        # The native service requires its signed parent launcher. This starts a
        # controller process, never codex exec/chat. OS/native app restrictions
        # still apply. This bridge is not an OS security sandbox.
        state = {"permissionProfile": {"type": "disabled", "fileSystem": {"type": "unrestricted"}},
                 "sandboxCwd": Path.cwd().as_uri()}
        self.process = subprocess.Popen([str(launcher), "sandbox", "--sandbox-state-json", json.dumps(state),
                                         "--", str(client), "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=sys.stderr, text=True, encoding="utf-8", start_new_session=True)
        self.messages = queue.Queue()
        self.serial = 0
        threading.Thread(target=self._read, daemon=True).start()
        try:
            response = self.request("initialize", {"protocolVersion": "2025-11-25",
                "capabilities": {"elicitation": {"form": {}}}, "clientInfo": {"name": "studentcrew", "version": "0.2"}})
            if "error" in response:
                raise ValueError("Native Computer Use initialization failed")
            self.send({"method": "notifications/initialized"})
        except BaseException:
            self.close()
            raise

    def _read(self):
        try:
            for line in self.process.stdout:
                self.messages.put(json.loads(line))
        finally:
            self.messages.put(None)

    def send(self, message):
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
        self.process.stdin.flush()

    def request(self, method, params, *, consent_names=()):
        self.serial += 1
        request_id = self.serial
        self.send({"id": request_id, "method": method, "params": params})
        deadline = time.monotonic() + 30
        while True:
            try:
                message = self.messages.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                raise ValueError("Native Computer Use timed out; action was not retried") from None
            if message is None:
                raise ValueError("Native Computer Use disconnected; action was not retried")
            if message.get("method") == "elicitation/create":
                params = message.get("params", {})
                schema = params.get("requestedSchema", {})
                expected = {f"Allow {host} to use {name}?" for name in consent_names for host in ("ChatGPT", "Codex")}
                # Accept only the exact app-use consent already authorized by
                # this task's app list. Unknown forms and privacy prompts decline.
                allowed = params.get("message") in expected and schema.get("type") == "object" and schema.get("properties") == {} and not schema.get("required")
                self.send({"id": message["id"], "result": {"action": "accept" if allowed else "decline", "content": {}}})
            elif message.get("id") == request_id:
                return message
            elif "method" in message and "id" in message:
                self.send({"id": message["id"], "error": {"code": -32601, "message": "Unsupported server request"}})

    def close(self):
        try:
            os.killpg(self.process.pid, signal.SIGTERM)
            self.process.wait(timeout=3)
        except ProcessLookupError:
            pass
        except subprocess.TimeoutExpired:
            os.killpg(self.process.pid, signal.SIGKILL)
            self.process.wait()
        for stream in (self.process.stdin, self.process.stdout):
            stream.close()


class Bridge:
    def __init__(self, apps, *, max_calls=1000, max_seconds=28800, native_factory=Native):
        if not 1 <= max_calls <= 10000 or not 1 <= max_seconds <= 86400:
            raise ValueError("Computer Use budget must be 1–10000 calls and 1–86400 seconds")
        self.apps, self.factory = apps, native_factory
        self.native = None
        self.started = self.last_used = time.monotonic()
        self.max_calls, self.max_seconds, self.calls = max_calls, max_seconds, 0
        self.observed = set()
        self.stopped = False

    def close(self):
        if self.native:
            self.native.close()
            self.native = None
        self.observed.clear()

    def idle(self):
        if time.monotonic() - self.last_used >= 60:
            self.close()  # release app holds while the worker is idle

    def request(self, method, params):
        if method == "initialize":
            return {"protocolVersion": "2025-11-25", "capabilities": {"tools": {}},
                    "serverInfo": {"name": "studentcrew-computer", "version": "0.2"},
                    "instructions": "Native Mac app control. Use exact allowed bundle IDs. Call get_app_state before EACH action, "
                        "then verify the result. Tools: get_app_state(app), press_key(app,key), type_text(app,text), "
                        "click(app,element_index or x,y), scroll and drag. Do not use shell/AppleScript to control apps. "
                        "Honor stop/permission errors. Only this task's apps are exposed; list_apps shows that list."}
        if method == "ping":
            return {}
        if method not in ("tools/list", "tools/call"):
            raise ValueError("Unsupported MCP method")
        if self.stopped or time.monotonic() - self.started >= self.max_seconds or self.calls >= self.max_calls:
            self.close()
            raise ValueError("Computer Use session stopped or its budget is exhausted")
        name = params.get("name")
        arguments = params.get("arguments", {})
        app = arguments.get("app") if isinstance(arguments, dict) else None
        if method == "tools/call":
            if name == "list_apps":
                return {"content": [{"type": "text", "text": json.dumps({"allowed_apps": list(self.apps)})}]}
            if name not in TOOLS or app not in self.apps:
                raise ValueError("Tool or app is outside this task's Computer Use scope")
            if name != "get_app_state" and app not in self.observed:
                raise ValueError("Call get_app_state for this app before acting (also after an idle release)")
            self.calls += 1
        if not self.native:
            self.native = self.factory()
        try:
            response = self.native.request(method, params, consent_names=self.apps.get(app, {}).get("names", []))
            self.last_used = time.monotonic()
            if "error" in response:
                raise ValueError("Native Computer Use request failed")
            result = response.get("result", {})
            if method == "tools/list":
                result = copy.deepcopy(result)
                tools = []
                for tool in result.get("tools", []):
                    if tool.get("name") not in TOOLS:
                        continue
                    tool["inputSchema"]["properties"]["app"]["enum"] = list(self.apps)
                    tools.append(tool)
                tools.append({"name": "list_apps", "description": "List only apps allowed for this task",
                              "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}})
                result["tools"] = tools
            else:
                texts = [block.get("text", "") for block in result.get("content", []) if block.get("type") == "text"]
                if any(text.startswith("The Mac is locked") for text in texts):
                    self.observed.clear()
                    result["isError"] = True
                if any("explicitly stopped by the user" in text for text in texts):
                    self.stopped = True
                    self.close()  # never recycle past an explicit stop
                elif name == "get_app_state":
                    if result.get("isError"):
                        self.observed.discard(app)
                    else:
                        self.observed.add(app)
                elif name != "get_app_state":
                    self.observed.discard(app)  # new state required after each action
            return result
        except BaseException:
            self.close()
            raise


def serve(bundle_ids, *, max_calls=1000, max_seconds=28800):
    bridge = Bridge(resolve_apps(bundle_ids), max_calls=max_calls, max_seconds=max_seconds)
    def terminate(signum, frame):
        raise SystemExit(128 + signum)
    previous = {sig: signal.signal(sig, terminate) for sig in (signal.SIGTERM, signal.SIGINT)}
    incoming = queue.Queue()
    def read():
        for line in sys.stdin:
            incoming.put(line)
        incoming.put(None)
    threading.Thread(target=read, daemon=True).start()
    try:
        while True:
            try:
                line = incoming.get(timeout=1)
            except queue.Empty:
                bridge.idle()
                continue
            if line is None:
                break
            request = {}
            try:
                request = json.loads(line)
                if not isinstance(request, dict):
                    request = {}
                    raise ValueError("MCP request must be an object")
                if "id" not in request:
                    continue
                params = request.get("params", {})
                if not isinstance(params, dict):
                    raise ValueError("MCP params must be an object")
                result = bridge.request(request.get("method"), params)
                response = {"jsonrpc": "2.0", "id": request["id"], "result": result}
            except (ValueError, OSError, subprocess.SubprocessError) as error:
                response = {"jsonrpc": "2.0", "id": request.get("id"), "error": {"code": -32000, "message": str(error)}}
            print(json.dumps(response), flush=True)
    finally:
        bridge.close()
        for sig, handler in previous.items():
            signal.signal(sig, handler)


def doctor():
    launcher, client = paths()
    native = Native()
    try:
        result = native.request("tools/list", {})
        if "error" in result:
            raise ValueError("Native Computer Use tool discovery failed")
        count = len(result.get("result", {}).get("tools", []))
        return f"Native controller ready ({count} tools).\nclient: {client}\nlauncher: {launcher}\nNo model or app action was run. App permissions are checked when testing starts."
    finally:
        native.close()
