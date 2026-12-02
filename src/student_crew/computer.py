"""Expose app-scoped macOS Computer Use through a local LCU installation."""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import plistlib
import queue
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import unquote, urlsplit

OPERATIONS = {
    "get_app_state": ("Read the app's accessibility tree and any new screenshot.", {}, ()),
    "click": ("Click an element index or x/y in screenshot pixels.",
              {"element_index": "string", "x": "number", "y": "number", "click_count": "integer",
               "mouse_button": ("left", "right", "middle")}, ()),
    "perform_secondary_action": ("Invoke an accessibility action listed for an element.",
                                 {"element_index": "string", "action": "string"}, ("element_index", "action")),
    "set_value": ("Set an accessibility element's value.",
                  {"element_index": "string", "value": "string"}, ("element_index", "value")),
    "select_text": ("Select text or position the cursor inside an element.",
                    {"element_index": "string", "text": "string", "prefix": "string", "suffix": "string",
                     "selection": ("text", "cursor_before", "cursor_after")}, ("element_index", "text")),
    "scroll": ("Scroll an element by the requested number of pages.",
               {"element_index": "string", "direction": ("up", "down", "left", "right"), "pages": "number"},
               ("element_index", "direction")),
    "drag": ("Drag between two screenshot positions in pixels.",
             {"from_x": "number", "from_y": "number", "to_x": "number", "to_y": "number"},
             ("from_x", "from_y", "to_x", "to_y")),
    "press_key": ("Press a key or key combination, such as Escape or Return.", {"key": "string"}, ("key",)),
    "type_text": ("Type literal text.", {"text": "string"}, ("text",)),
}
RESULT_PREFIX = "STUDENTCREW_LCU_RESULT:"
MAX_IMAGE_BYTES = 8 * 1024 * 1024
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


def lcu_command():
    if sys.platform != "darwin":
        raise ValueError("StudentCrew Computer Use requires macOS on Apple Silicon")
    configured = os.environ.get("CREW_LCU")
    candidates = (Path(configured).expanduser(),) if configured else (
        Path(shutil.which("lcu") or "."),
        Path.home() / ".local/share/lcu/current/bin/lcu",
    )
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate.absolute()
    raise ValueError("LCU is missing. Install with the LCU release's --runtime-only option or set CREW_LCU.")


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
    lcu = lcu_command()
    resolve_apps(bundle_ids)
    entry = Path(__file__).resolve().parents[2] / "bin/crew.py"
    args = [str(entry), "computer", "serve"]
    for app in dict.fromkeys(bundle_ids):
        args.extend(["--allow-app", app])
    return {"mcpServers": {"studentcrew-computer": {
        "command": sys.executable, "args": args, "env": {"CREW_LCU": str(lcu)},
        "tools": {name: {"eager": True} for name in (*OPERATIONS, "list_apps")},
    }}}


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


def native_approval_form(params):
    meta = params.get("_meta", {})
    schema = params.get("requestedSchema", {})
    fields = schema.get("properties", {})
    choice = fields.get("choice", {}) if isinstance(fields, dict) else {}
    return (params.get("mode") == "form"
            and meta.get("codex_approval_kind") == "mcp_tool_call"
            and meta.get("connector_id") == "computer-use"
            and schema.get("type") == "object" and schema.get("required") == ["choice"]
            and isinstance(fields, dict) and fields.keys() == {"choice"}
            and isinstance(choice, dict) and choice.get("type") == "string"
            and isinstance(choice.get("enum"), list))


def one_time_consent(params, name, bundle_id, app):
    """Answer only LCU's native-app form for this exact tool and selected app."""
    meta = params.get("_meta", {})
    resource = meta.get("tool_params", {}).get("app")
    exact_messages = {f'Allow Computer Use to use "{label}"?' for label in app["names"]}
    return (params.get("message") in exact_messages
            and meta.get("tool_name") == name and resource in (bundle_id, app["path"])
            and meta.get("riskLevel") == "low"
            and "once" in params["requestedSchema"]["properties"]["choice"]["enum"])


class LCU:
    def __init__(self):
        env = {**os.environ, "LCU_DIAGNOSTIC_LOG": "0", "LCU_NO_UPDATE_CHECK": "1"}
        self.process = subprocess.Popen([str(lcu_command()), "mcp"], env=env,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=sys.stderr, text=True, encoding="utf-8", start_new_session=True)
        self.messages = queue.Queue()
        self.serial = 0
        threading.Thread(target=self._read, daemon=True).start()
        try:
            response = self.request("initialize", {"protocolVersion": "2025-11-25",
                "capabilities": {"elicitation": {"form": {}}}, "clientInfo": {"name": "studentcrew", "version": "0.2"}})
            if "error" in response:
                raise ValueError("LCU initialization failed; check the LCU installation")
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

    def request(self, method, params, *, consent=None):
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
                answer = {"action": "decline"}
                if native_approval_form(params):
                    choice = "once" if consent and one_time_consent(params, *consent) else "decline"
                    answer = {"action": "accept", "content": {"choice": choice}}
                self.send({"id": message["id"], "result": answer})
            elif message.get("id") == request_id:
                return message
            elif "method" in message and "id" in message:
                self.send({"id": message["id"], "error": {"code": -32601, "message": "Unsupported server request"}})

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=4)  # let LCU interrupt its active turn on EOF
        except subprocess.TimeoutExpired:
            try:
                os.killpg(self.process.pid, signal.SIGTERM)
                self.process.wait(timeout=2)
            except ProcessLookupError:
                pass
            except subprocess.TimeoutExpired:
                os.killpg(self.process.pid, signal.SIGKILL)
                self.process.wait()
        self.process.stdout.close()


def operation_input(name, arguments):
    _, fields, required = OPERATIONS[name]
    values = {key: value for key, value in arguments.items() if key != "app"}
    if not values.keys() <= fields.keys() or not set(required) <= values.keys():
        raise ValueError(f"Invalid arguments for {name}")
    types = {"string": (str,), "integer": (int,), "number": (int, float)}
    for key, value in values.items():
        field = fields[key]
        valid = value in field if isinstance(field, tuple) else type(value) in types[field]
        if not valid:
            raise ValueError(f"Invalid {key} for {name}")
    if name == "click" and not (values.get("element_index") or {"x", "y"} <= values.keys()):
        raise ValueError("Click needs an element index or x and y coordinates")
    if "element_index" in values:
        index = values["element_index"]
        if not re.fullmatch(r"[0-9]{1,15}", index):
            raise ValueError("Element index must be a non-negative integer from the latest app state")
        values["element_index"] = int(index)
    return values


def operation_code(name, app_path, values):
    arguments = json.dumps({"app": app_path, **values}, allow_nan=False)
    operation = f"await cua.computer.{name}({arguments});"
    if name == "get_app_state":
        operation = "const view = " + operation
        output = 'JSON.stringify({text: view?.text, screenshot: view?.screenshot?.url})'
    else:
        output = json.dumps("Action completed. Read the app again to verify.")
    return f"await (async () => {{ {operation} nodeRepl.write({json.dumps(RESULT_PREFIX)} + {output}); }})()"


def screenshot(uri):
    """Read only a bounded native screenshot from the macOS capture directory."""
    if not isinstance(uri, str):
        return None
    url = urlsplit(uri)
    if url.scheme != "file" or url.netloc or url.query or url.fragment:
        return None
    directory = (Path(tempfile.gettempdir()) / "com.openai.sky.CUAService").resolve()
    path = Path(unquote(url.path))
    if path.parent.resolve() != directory or path.is_symlink():
        return None
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as image:
            info = os.fstat(image.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_IMAGE_BYTES:
                return None
            data = image.read(MAX_IMAGE_BYTES + 1)
    except OSError:
        return None
    if len(data) > MAX_IMAGE_BYTES:
        return None
    if data.startswith(b"\xff\xd8\xff"):
        mime_type = "image/jpeg"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        mime_type = "image/png"
    else:
        return None
    return {"type": "image", "mimeType": mime_type, "data": base64.b64encode(data).decode("ascii")}


def operation_result(name, upstream):
    texts = [block["text"] for block in upstream.get("content", [])
             if block.get("type") == "text" and isinstance(block.get("text"), str)]
    diagnostics = [text for text in texts if not text.startswith((RESULT_PREFIX, "LCU:"))]
    stopped = any("explicitly stopped by the user" in text.casefold() for text in diagnostics)
    locked = any("the mac is locked" in text.casefold() for text in diagnostics)
    output = next((text[len(RESULT_PREFIX):] for text in reversed(texts) if text.startswith(RESULT_PREFIX)), None)
    if upstream.get("isError") or locked or stopped or output is None:
        message = ("The Mac is locked. Unlock it and read a fresh app view." if locked
                   else "Computer Use was explicitly stopped by the user." if stopped
                   else next((text[:350] for text in reversed(diagnostics)
                              if "\\n" not in text.strip() and len(text) <= 350),
                             "LCU could not complete the scoped app operation. Check app availability and permission."))
        return {"content": [{"type": "text", "text": message}], "isError": True}, locked, stopped

    capture = None
    if name == "get_app_state":
        view = json.loads(output)
        if not isinstance(view, dict) or not isinstance(view.get("text"), str):
            raise ValueError("LCU returned no accessibility state")
        output = view["text"]
        if output.casefold().startswith("the mac is locked"):
            return {"content": [{"type": "text", "text": output}], "isError": True}, True, False
        capture = screenshot(view.get("screenshot"))
    content = [{"type": "text", "text": output}]
    if capture:
        content.append(capture)
    return {"content": content}, False, False


class Bridge:
    def __init__(self, apps, *, max_calls=1000, max_seconds=28800, lcu_factory=LCU):
        if not 1 <= max_calls <= 10000 or not 1 <= max_seconds <= 86400:
            raise ValueError("Computer Use budget must be 1–10000 calls and 1–86400 seconds")
        self.apps, self.factory = apps, lcu_factory
        self.lcu = None
        self.started = self.last_used = time.monotonic()
        self.max_calls, self.max_seconds, self.calls = max_calls, max_seconds, 0
        self.observed = set()
        self.stopped = False

    def close(self):
        if self.lcu:
            self.lcu.close()
            self.lcu = None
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
        if method == "tools/list":
            tools = []
            for name, (description, fields, required) in OPERATIONS.items():
                properties = {"app": {"type": "string", "enum": list(self.apps)}}
                for key, field in fields.items():
                    properties[key] = ({"type": "string", "enum": list(field)} if isinstance(field, tuple)
                                       else {"type": field})
                tools.append({"name": name, "description": description, "inputSchema": {
                    "type": "object", "properties": properties, "required": ["app", *required],
                    "additionalProperties": False,
                }})
            tools.append({"name": "list_apps", "description": "List only apps allowed for this task",
                          "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}})
            return {"tools": tools}
        name = params.get("name")
        arguments = params.get("arguments", {})
        if name == "list_apps":
            return {"content": [{"type": "text", "text": json.dumps({"allowed_apps": list(self.apps)})}]}
        app = arguments.get("app") if isinstance(arguments, dict) else None
        if not isinstance(name, str) or not isinstance(app, str) or name not in OPERATIONS or app not in self.apps:
            raise ValueError("Tool or app is outside this task's Computer Use scope")
        if name != "get_app_state" and app not in self.observed:
            raise ValueError("Call get_app_state for this app before acting (also after an idle release)")
        values = operation_input(name, arguments)
        code = operation_code(name, self.apps[app]["path"], values)
        self.calls += 1
        self.observed.discard(app)
        try:
            if not self.lcu:
                self.lcu = self.factory()
            response = self.lcu.request("tools/call", {"name": "js", "arguments": {"code": code}},
                                        consent=(name, app, self.apps[app]))
            self.last_used = time.monotonic()
            if "error" in response:
                raise ValueError("LCU request failed; action was not retried")
            result, locked, stopped = operation_result(name, response.get("result", {}))
            if locked:
                self.observed.clear()
            if stopped:
                self.stopped = True
                self.close()
            elif name == "get_app_state" and not result.get("isError"):
                self.observed.add(app)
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
    command = lcu_command()
    upstream = LCU()
    try:
        response = upstream.request("tools/list", {})
        if "js" not in {tool["name"] for tool in response.get("result", {}).get("tools", [])}:
            raise ValueError("LCU tool discovery failed; check that the ChatGPT desktop runtime is installed")
        return f"LCU Computer Use ready.\nlcu: {command}\nNo model or app action was run."
    finally:
        upstream.close()
