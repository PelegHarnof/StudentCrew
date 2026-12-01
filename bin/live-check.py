#!/usr/bin/env python3
"""Live check for the parts the unit tests can't prove: real Herdr + real agents.

Run it from a plain shell pane inside Herdr (not from inside Codex):

    ./bin/live-check            # AGY only
    ./bin/live-check --kiro     # also Kiro (spends a few credits)

For each agent it opens a tab in a throwaway repo, starts the agent with the
crew's profile args, asks it to write one file, waits, and checks what Herdr
reported. Results go to state/live-check.json. It closes only the tabs it made.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from student_crew import crew  # noqa: E402


def check(profile_name: str, repo: Path) -> dict:
    profile = crew.config()["agents"][profile_name]
    name = f"live-{profile_name}-{uuid.uuid4().hex[:8]}"[:32]
    result = {"profile": profile_name, "args": profile.get("args", [])}
    tab = crew.herdr("tab", "create", "--cwd", str(repo), "--label", f"live:{profile_name}", "--no-focus")
    pane = tab["root_pane"]["pane_id"]
    result["tab"] = tab["tab"]["tab_id"]
    try:
        started = time.time()
        try:
            info = crew.herdr("agent", "start", name, "--kind", profile["kind"], "--pane", pane,
                              "--timeout", "90000", "--", *profile.get("args", []), timeout=100)["agent"]
        except crew.CrewError as error:
            result.update(start="failed", error=str(error), code=error.code)
            if error.code == "agent_not_ready":
                print(f"  {profile_name}: startup is waiting on a dialog in tab live:{profile_name}. "
                      "Answer it there, then press Enter here.")
                input()
                info = crew.herdr("agent", "get", name)["agent"]
                result["start"] = "ok-after-dialog"
            else:
                return result
        result.setdefault("start", "ok")
        result["start_seconds"] = round(time.time() - started, 1)
        result["seq_before"] = info.get("completion_seq")
        target = repo / f"{profile_name}.txt"
        if profile["kind"] == "kiro":
            input(f"Enable /autonomous on in tab live:{profile_name}, then press Enter here after Kiro confirms it: ")
        started = time.time()
        waited = crew.herdr("agent", "prompt", name,
                            f"Create a file named {target.name} in the current directory containing exactly OK. "
                            "Then reply with the single word DONE.",
                            "--wait", "--timeout", "300000", timeout=310)
        result["wait_returned"] = waited.get("agent", {}).get("agent_status")
        result["turn_seconds"] = round(time.time() - started, 1)
        after = crew.herdr("agent", "get", name)["agent"]
        result["status_after"] = after.get("agent_status")
        result["seq_after"] = after.get("completion_seq")
        result["seq_advanced"] = after.get("completion_seq") != result["seq_before"]
        result["file_written"] = target.is_file() and target.read_text().strip() == "OK"
        if result["wait_returned"] == "blocked":
            result["note"] = "blocked on an approval dialog; normal-permission profiles need the captain for writes"
        return result
    except crew.CrewError as error:
        result.update(error=str(error), code=error.code)
        return result
    finally:
        blocked = "blocked" in (result.get("wait_returned"), result.get("status_after"))
        startup_blocked = result.get("code") == "agent_not_ready" and not result.get("file_written")
        if not (blocked or startup_blocked):
            crew.close_tab(result.get("tab"))


def main() -> int:
    parser = argparse.ArgumentParser(prog="live-check", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--kiro", action="store_true", help="also check Kiro (spends credits)")
    args = parser.parse_args()
    try:
        crew.require_herdr()
    except crew.CrewError as error:
        print(error)
        return 2
    repo = Path(tempfile.mkdtemp(prefix="crew-live-", dir=crew.state_dir()))
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    profiles = ["agy"] + (["kiro"] if args.kiro else [])
    results = []
    for name in profiles:
        print(f"checking {name} ...", flush=True)
        row = check(name, repo)
        results.append(row)
        ok = row.get("file_written") and row.get("seq_advanced")
        print(f"  {name}: {'PASS' if ok else 'CHECK'} {json.dumps(row)}", flush=True)
    out = crew.state_dir() / "live-check.json"
    crew.write_json(out, {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "repo": str(repo), "results": results})
    print(f"saved {out}")
    return 0 if all(r.get("file_written") and r.get("seq_advanced") for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
