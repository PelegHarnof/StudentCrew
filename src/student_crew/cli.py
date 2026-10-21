from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

from . import __version__
from .benchmark import compare_pair, launch_pair, prepare_pair
from .errors import CrewError
from .handoff import resume_in_herdr
from .herdr import Herdr
from .reporting import export_public, summary
from .repository import prepare
from .storage import RunStore
from .telemetry import import_usage
from .workflow import annotate, bind, dispatch, finish, recover, verify


def doctor():
    observations = {}
    for name in ("herdr", "codex", "kiro-cli", "agy"):
        executable = shutil.which(name)
        row = {"installed": bool(executable), "version": None}
        if executable:
            try:
                process = subprocess.run([executable, "--version"], capture_output=True, text=True, timeout=10)
                row["version"] = process.stdout.strip().splitlines()[0] if process.stdout.strip() else None
            except (OSError, subprocess.TimeoutExpired):
                row["version"] = "unavailable"
        observations[name] = row
    context = os.environ.get("HERDR_ENV") == "1" and bool(os.environ.get("HERDR_PANE_ID"))
    return {"crew_version": __version__, "binaries": observations, "herdr_context_ready": context,
            "live_session_inspected": False, "account_entitlements": "not_verified",
            "google_model": "gemini-3.8-flash-high", "kiro_monthly_credits_user_reported": 1000,
            "next_step": "Run crew inside a Herdr-managed pane" if not context else "Bind explicit agents in the isolated task working copy"}


def parser():
    root = argparse.ArgumentParser(prog="crew", description="Herdr-native coding runs and auditable benchmark evidence")
    root.add_argument("--version", action="version", version=__version__)
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor")
    resume = commands.add_parser("resume-in-herdr", help="Resume an existing Codex conversation from a Herdr shell")
    resume.add_argument("--session", help="Existing conversation UUID; otherwise use private local handoff config")
    create = commands.add_parser("prepare")
    create.add_argument("--repo", required=True)
    create.add_argument("--task", required=True, help="JSON task file")
    create.add_argument("--mode", choices=("crew", "codex"), default="crew")
    create.add_argument("--base", default="HEAD")
    for command in ("bind", "start", "split", "dispatch", "verify", "status", "finish", "recover", "annotate", "ingest-usage", "export-public"):
        item = commands.add_parser(command)
        item.add_argument("--run", required=True, help="Absolute run directory returned by prepare")
        if command in ("bind", "start", "dispatch", "ingest-usage"):
            item.add_argument("--role", required=True, choices=("coordinator", "builder", "scout", "reviewer"))
        if command == "bind":
            item.add_argument("--target", required=True)
        elif command == "start":
            item.add_argument("--pane", required=True)
            item.add_argument("--name", required=True)
            item.add_argument("--model")
        elif command == "split":
            item.add_argument("--direction", choices=("right", "down"), required=True)
        elif command == "dispatch":
            item.add_argument("--instruction-file", required=True)
            item.add_argument("--timeout-ms", type=int, default=30000)
        elif command == "finish":
            item.add_argument("--decision", required=True, help="JSON containing verdict, reason, snapshot_hash")
        elif command == "recover":
            item.add_argument("--dispatch-id", required=True)
            item.add_argument("--evidence", required=True, help="Written note describing the inspected execution")
        elif command == "annotate":
            item.add_argument("--kind", required=True, choices=("human_approval", "clarification", "manual_repair", "environment_change"))
            item.add_argument("--note-file", required=True)
        elif command == "ingest-usage":
            item.add_argument("--provider", choices=("codex", "kiro", "agy"), required=True)
            item.add_argument("--trace", required=True)
            item.add_argument("--measurement-id", required=True)
            item.add_argument("--actual-model", required=True)
        elif command == "export-public":
            item.add_argument("--output", required=True)
    bench = commands.add_parser("benchmark")
    sub = bench.add_subparsers(dest="benchmark_command", required=True)
    make = sub.add_parser("prepare")
    make.add_argument("--repo", required=True)
    make.add_argument("--task", required=True)
    make.add_argument("--base", default="HEAD")
    make.add_argument("--codex-model", required=True)
    compare = sub.add_parser("compare")
    compare.add_argument("--pair", required=True)
    launch = sub.add_parser("launch")
    launch.add_argument("--pair", required=True)
    launch.add_argument("--instruction-file", required=True)
    launch.add_argument("--timeout-ms", type=int, default=600000)
    return root


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "doctor":
            result = doctor()
        elif args.command == "resume-in-herdr":
            resume_in_herdr(args.session)
            return 0
        elif args.command == "prepare":
            store = prepare(args.repo, json.loads(Path(args.task).read_text()), mode=args.mode, base=args.base)
            result = {"run": str(store.path), "worktree": store.load()["worktree"]}
        elif args.command == "benchmark":
            if args.benchmark_command == "prepare":
                path, result = prepare_pair(args.repo, json.loads(Path(args.task).read_text()), base=args.base,
                                            codex_model=args.codex_model)
                result = {**result, "pair_file": str(path / "pair.json")}
            elif args.benchmark_command == "launch":
                result = launch_pair(args.pair, instruction=Path(args.instruction_file).read_text(), timeout_ms=args.timeout_ms)
            else:
                result = compare_pair(args.pair)
        else:
            store = RunStore(args.run)
            if args.command == "bind":
                result = bind(store, role=args.role, target=args.target)
            elif args.command == "split":
                result = Herdr().split(direction=args.direction, cwd=store.load()["worktree"])
                store.append("pane.created", {"result": result})
            elif args.command == "start":
                run = store.load()
                if run["mode"] == "codex" and args.role != "coordinator":
                    raise CrewError("Codex-only runs cannot start crew workers")
                model = args.model
                if args.role == "coordinator" and run.get("codex_model"):
                    if model and model != run["codex_model"]:
                        raise CrewError("Benchmark coordinator model must match the predeclared model")
                    model = run["codex_model"]
                transport = Herdr()
                transport.require_context()
                startup_id = "startup-" + uuid.uuid4().hex[:12]
                store.append("agent.starting", {"role": args.role, "pane_id": args.pane,
                                                "requested_model": model, "startup_id": startup_id})
                try:
                    started = transport.start(args.role, args.pane, args.name, model=model, run_dir=store.path)
                except CrewError as error:
                    artifact = store.artifact(startup_id + ".error.json", json.dumps({"message": str(error)}))
                    store.append("agent.start_failed", {"role": args.role, "artifact": artifact})
                    raise
                artifact = store.artifact(startup_id + ".json", json.dumps(started))
                store.append("agent.started", {"role": args.role, "requested_model": model, "artifact": artifact})
                result = bind(store, role=args.role, target=started["agent"]["pane_id"], transport=transport)
            elif args.command == "dispatch":
                result = dispatch(store, role=args.role, instruction=Path(args.instruction_file).read_text(), timeout_ms=args.timeout_ms)
            elif args.command == "verify":
                result = verify(store)
            elif args.command == "status":
                result = summary(store)
            elif args.command == "finish":
                result = finish(store, decision=json.loads(Path(args.decision).read_text()))
                result = {"run_id": result["run_id"], "status": result["status"], "elapsed_s": result["elapsed_s"]}
            elif args.command == "recover":
                result = recover(store, dispatch_id=args.dispatch_id, evidence_file=args.evidence)
            elif args.command == "annotate":
                result = annotate(store, kind=args.kind, note_file=args.note_file)
            elif args.command == "ingest-usage":
                result = import_usage(store, provider=args.provider, role=args.role, trace=args.trace,
                                      measurement_id=args.measurement_id, actual_model=args.actual_model)
            else:
                result = export_public(store, args.output)
        print(json.dumps(result, indent=2))
        if args.command == "verify" and not result["passed"]:
            return 1
        return 0
    except (CrewError, OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(json.dumps({"error": type(error).__name__, "message": str(error)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
