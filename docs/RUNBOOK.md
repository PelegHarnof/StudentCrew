# Local runbook

Run from the StudentCrew project root. `bin/crew` needs Python 3.11+ and no package install. Development tests need pytest in the selected Python environment.

## Readiness

```sh
./bin/crew doctor
./bin/crew --help
./bin/crew benchmark --help
```

Open Herdr normally in a terminal and run Codex/crew inside its pane. Do not set Herdr environment variables yourself or control another client's focused session from an unrelated desktop chat.

To continue the existing conversation, run `./bin/crew resume-in-herdr` directly in a Herdr terminal shell. The private local handoff config supplies its UUID; use `--session` on other installations. This resumes with `--no-daemon` and sends the continuation prompt automatically. See [Herdr setup](HERDR_SETUP.md) for skill loading, roles, integrations, and context troubleshooting.

## Prepare a task

Copy `config/task.example.json` to a private file. Describe the feature and replace its deliberately failing check with real project acceptance commands. Checks are argument arrays, not shell strings.

```sh
./bin/crew prepare --repo /absolute/path/to/application --task /absolute/path/to/task.json
```

The response gives a run directory and isolated working copy. Existing uncommitted edits are recorded and left in the original checkout; they are not silently included. The examples below use the returned run directory:

```sh
RUN=/absolute/path/returned/by/prepare
./bin/crew status --run "$RUN"
```

## Start or bind workers

Inside Herdr, explicitly choose a split direction suited to the current layout:

```sh
./bin/crew split --run "$RUN" --direction down
```

Read `pane.pane_id` from the wrapper's JSON result. Never guess IDs. Start the builder in that available shell pane:

```sh
./bin/crew start --run "$RUN" --role builder --pane RETURNED_PANE_ID --name crew-builder
```

Create another explicit split and start the reviewer:

```sh
./bin/crew start --run "$RUN" --role reviewer --pane RETURNED_PANE_ID --name crew-reviewer
```

Kiro requests Opus 5.5. AGY requests Gemini 3.8 Flash High with plan mode and sandbox. Permissions remain active. For sign-in/approval blocks, inspect the UI and have the user complete the action. Do not automatically approve dialogs or silently change models.

An existing agent must be in this run's working copy:

```sh
./bin/crew bind --run "$RUN" --role builder --target ACTUAL_AGENT_NAME_OR_PANE_ID
```

Kind, working directory, and occupant identity are checked.

## Execute and verify

Write a private instruction file, then submit bounded work:

```sh
./bin/crew dispatch --run "$RUN" --role builder --instruction-file /absolute/path/to/instruction.txt --timeout-ms 600000
./bin/crew verify --run "$RUN"
./bin/crew dispatch --run "$RUN" --role reviewer --instruction-file /absolute/path/to/review.txt --timeout-ms 600000
./bin/crew status --run "$RUN"
```

Verify exits nonzero for failed/missing checks, timeout, launch failure, or source mutation. Review follows a verified candidate. Truncated review text cannot satisfy acceptance. Inspect private response artifacts, fix real defects, and reverify/review changed code.

Each check gets a fresh private Python cache prefix and disables bytecode writes, so old project bytecode cannot hide a quick source edit. Declare any additional language/build-cache preparation in the project checks and benchmark protocol; the runner does not silently delete application caches.

The coordinator writes a private decision file:

```json
{"verdict":"accept","reason":"Evidence and resolution of findings","snapshot_hash":"current_verified_snapshot_hash"}
```

After all agents settle:

```sh
./bin/crew finish --run "$RUN" --decision /absolute/path/to/decision.json
```

This records a reviewable result; it does not merge, deploy, push, or publish.

## Recovery and human work

After an uncertain submission, inspect the agent/source before any resend. When settled, record the observation:

```sh
./bin/crew recover --run "$RUN" --dispatch-id ACTUAL_CALL_ID --evidence /absolute/path/to/inspection.txt
```

Recovery records inspection and clears old checks/review. It does not assert the original prompt ran or that the feature works. New verification is required.

Record human actions with private notes:

```sh
./bin/crew annotate --run "$RUN" --kind human_approval --note-file /absolute/path/to/note.txt
```

Other kinds: `clarification`, `manual_repair`, `environment_change`. Manual annotation coverage requires auditing.

## Usage and public evidence

Import native traces once per invocation with stable IDs, including all coordinator turns:

```sh
./bin/crew ingest-usage --run "$RUN" --provider codex --role coordinator --trace /absolute/path/to/native.jsonl --measurement-id coordinator-call-1 --actual-model ACTUAL_MODEL_ID
./bin/crew export-public --run "$RUN" --output /absolute/path/to/new/export-directory
```

Codex `turn.completed` JSONL and AGY result envelopes are supported. Import an AGY cumulative session trace once at its final cumulative result. Kiro token import rejects unverified schemas. Do not call a partial trace a complete measurement.

Review public exports before publication. Raw source and terminal evidence stay local. Native agent internals are only as complete as attached native traces; they are not inferred from completion badges.
