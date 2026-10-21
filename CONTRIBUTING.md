# Contributing

StudentCrew is a small, source-checkout-based project. Keep changes focused and preserve its zero-runtime-dependency design.

## Local setup

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pytest -q
```

The test suite uses temporary Git repositories and a fake Herdr. It does not need signed-in agents, subscriptions or API keys.

For a change to the coordinator launcher, also run `sh -n bin/coordinator`. For a change to a live agent workflow, describe the real end-to-end exercise and any permissions it required. Do not claim a live pass from source inspection alone or add a large generated test suite for a small edit.

## Design boundaries

- Herdr is the runtime and messaging engine.
- Each worker owns a worktree and writes a durable report.
- The watcher wakes the coordinator on events; it must not generate periodic model check-ins.
- A build receives a fresh review, and the owner approves integration.
- Preserve history, uncommitted user edits, private local data and existing agent sessions.

Follow [AGENTS.md](AGENTS.md) for crew work. Include the concrete problem, resulting behavior, validation and remaining limitations in a change description. Never include credentials or private terminal captures.

Before a public release, complete [the readiness checklist](docs/RELEASE_READINESS.md). The repository is private during validation; an MIT license does not change that visibility setting.
