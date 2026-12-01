# Contributing

StudentCrew is a small project that runs from a source checkout. Keep changes focused and keep it free of third-party runtime Python dependencies.

## Local setup

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pytest -q
python tools/check_repo.py
```

On Windows, activate with `.venv\Scripts\activate` and use `".[dev]"` with double quotes.

The suite uses temporary Git repositories, a fake Herdr (`CREW_HERDR`) and isolated `CREW_HOME`, `CREW_WORKTREES`, `AGY_SETTINGS_PATH` and `CREW_PRIVATE_DIR` locations. It does not need signed-in agents, accounts or API keys, and new tests must not touch your real Herdr session or agent settings. CI runs the same tests on Ubuntu, macOS and Windows with Python 3.11 and 3.13, plus shell and PowerShell syntax checks and launcher smoke runs. It runs for pushes to `main`, `slim` and `crew/**` branches and for pull requests. These are fixture checks, not live agent or clean-install runs.

The separate repository-quality job checks Markdown links/anchors, runtime
configuration, source-archive contents, packaged license notices and Git history
with a pinned, checksum-verified Gitleaks binary. It downloads build/check tools,
not provider CLIs, and makes no model calls. [Release validation](docs/RELEASING.md)
documents the corresponding local commands.

The editable install is for development tools. At runtime, the `bin/` launchers pick a Python 3.11+ (see [docs/SETUP.md](docs/SETUP.md)) and read `config/` and `prompts/` from the checkout, so a standalone wheel is not a supported setup.

## Checking a change

- **Launchers and setup** (`bin/`): run `sh -n` on each POSIX script and `./bin/setup` (check only). Setup changes must be exercised with fake tools and installers on an isolated PATH; never run real installers on your machine just to test setup. Keep the `.cmd` files CRLF (`.gitattributes` enforces it).
- **Python behavior**: run the existing suite. Add a test only when it covers the behavior you changed; don't generate large suites for small edits.
- **Live agent workflow**: exercise it for real inside Herdr (for example `./bin/live-check`, or a scratch-repo `crew spawn`) and record what you ran and saw, including any prompts you answered. `./bin/live-check --kiro` waits for local Kiro Autonomous mode and sends a test prompt that uses Kiro credits.
- **Docs only**: run `python tools/check_repo.py`; check commands against CLI help. Keep feature status, permissions, costs and platform evidence consistent across the README and guides. Don't claim a live pass from reading source.
- **Upstream adaptations**: identify the exact project/version and adapted behavior in `third_party/README.md`, retain its required license notice, and verify it is included in the source/wheel license files. Keep design inspiration separate from copied or adapted code.

## Design boundaries

- Herdr manages worker sessions and state. The Codex queue delivers coordinator updates.
- Tasks use Git worktrees and durable reports. A build's reviewer uses its worktree and writes a separate review report.
- The watcher wakes the coordinator on events; it must not add periodic model check-ins.
- Builds get an automatic AGY review by default. The user approves merges, and the coordinator pushes only with the user's permission. Workers leave their changes on local branches.
- Permission defaults change only by an explicit maintainer decision. The Kiro profile uses local V3 Autonomous mode with Kiro’s command sandbox.
- Preserve history, uncommitted edits, private local data and existing agent sessions.
- Keep the student workflow focused: a single coordinator, visible workers,
  allowance-aware routing, useful reports and scoped testing. Large fleets,
  general token telemetry and account-management dashboards are outside the
  current goal.

## Working with the crew

Follow [AGENTS.md](AGENTS.md) for crew work. Workers commit on their `crew/<task-id>` branch and finish with a report in this shape:

```
Status: done | needs-decision | failed
Summary: what changed and why
Changed: files
Verified: what you ran and what you saw
Open: questions, risks, follow-ups (or "none")
```

Use the same points in any change description: the problem, the resulting behavior, how you verified it and what remains open.

Keep credentials, `.env` files, raw terminal captures and local evidence out of tracked files. They belong in the ignored `state/`, `.crew/`, `private/` or `config/agents.local.json` locations. See [SECURITY.md](SECURITY.md).
