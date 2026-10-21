# StudentCrew

A Herdr-native coding crew that uses Codex Plus, Kiro student credits, and Gemini 3.8 Flash High. Codex coordinates, Kiro implements substantial changes, and AGY investigates and reviews. Direct commands determine whether checks pass.

**Version 0.1: the local foundation is implemented and tested with synthetic agents. Live Herdr/provider integration is pending. No feature benchmark has run.**

- [Build status](docs/BUILD_STATUS.md): what works and the next live check.
- [Runbook](docs/RUNBOOK.md): commands and Herdr worker setup.
- [Herdr setup](docs/HERDR_SETUP.md): shared skill instructions and one-command conversation handoff.
- [Benchmark protocol](docs/benchmarks/PROTOCOL.md): the later parallel comparison against Codex alone.
- [Architecture decision](docs/decisions/2026-10-17-herdr-and-benchmark.md): communication, measurement, and publication.
- [Development record](docs/BUILDLOG.md): decisions and meaningful failures.

## Start

Requires Python 3.11+, Git, and Herdr. The runtime has no Python package dependencies.

```sh
./bin/crew doctor
./bin/crew --help
```

Doctor checks installed versions and inherited context. It does not sign in, inspect a live session, start an agent, or establish entitlement. Live commands require inherited `HERDR_ENV=1` and `HERDR_PANE_ID`. Do not set these variables manually to bypass the check.

## Evidence

Harness calls have private requests, visible response snapshots, source hashes, lifecycle outcomes, and timings. Checks have full output, exit codes, deadlines, and source identity checks. An event hash chain preserves ordering and detects inconsistent edits; it is not independent attestation. Provider-native traces can be imported with provenance.

Raw evidence stays in Git-ignored `.crew/` directories with private permissions. `export-public` creates allowlisted metrics and milestones without prompts, code, terminal text, command arguments, or paths. It does not publish anything.

Unobservable tokens remain unknown. Current imports cover Codex JSONL turn usage and AGY result-envelope usage. Kiro's native schema and complete interactive-session accounting require the live step. A completion badge is neither usage evidence nor a passing test.

## Development

```sh
python3 -m pip install -e '.[dev]'
python3 -m pytest -q
```

Use a Python environment with pytest for development. Initial tests used existing Python 3.13.3; the CLI also runs under the locally selected Python 3.14. No dependencies were downloaded during this build.

Planning, historical proposals, installed-vendor snapshots, private development evidence, and account details are Git-ignored. Source and portable docs support eventual publication; no remote, public repository, license choice, or social post has been created.
