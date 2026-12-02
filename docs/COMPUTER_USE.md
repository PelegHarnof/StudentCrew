# Computer Use with Antigravity

StudentCrew uses [LCU](https://github.com/amontlabs/lcu) on Apple Silicon macOS
to connect Antigravity to the same Computer Use runtime that Codex uses in the
ChatGPT desktop app. You choose which Mac apps the worker can access for a
task. Antigravity uses its own allowance to operate those apps.
The coordinator still uses its own allowance when you discuss or dispatch a
task in Codex.

## Install and check

In the ChatGPT desktop app on your Mac, select Codex and enable **Settings →
Computer use → Any App**. Grant Screen Recording and Accessibility when
macOS asks. Keep the Mac awake and unlocked while StudentCrew runs app tests.
See [OpenAI’s Computer Use setup](https://learn.chatgpt.com/docs/computer-use#set-up-computer-use).

Download the Apple Silicon release archive and its matching SHA-256 file from
[LCU releases](https://github.com/amontlabs/lcu/releases). StudentCrew was
verified with LCU [v0.16.0](https://github.com/amontlabs/lcu/releases/tag/v0.16.0).
Verify the checksum and extract the archive as described in
[LCU's install guide](https://github.com/amontlabs/lcu/blob/v0.16.0/docs/INSTALLATION.md).
From the extracted release directory, run:

```sh
./scripts/install.sh --runtime-only
```

Back in the StudentCrew checkout, check that LCU can connect:

```sh
./bin/crew computer doctor
```

StudentCrew finds `lcu` on PATH or at `~/.local/share/lcu/current/bin/lcu`.
Set `CREW_LCU` to the absolute executable path if you installed it elsewhere.
The doctor checks tool discovery without a model prompt or an app action.

## Enable Computer Use for a task

If StudentCrew cannot find a local development build, launch that build first.

From the launched coordinator, dispatch an AGY test with exact app bundle IDs:

```sh
./bin/crew spawn mac-check --agent agy-unattended --kind test \
  --repo /absolute/path/to/your/project \
  --computer-app com.example.YourMacApp \
  --task 'Launch the test build. Create a disposable document, edit it, save it in the worktree, reopen it and verify its contents. Report each result.'
```

Use `agy-unattended` only for a test the owner has authorized to skip AGY tool
prompts. The regular `agy` profile requests Antigravity Auto mode, where MCP
calls may still ask for approval. Repeat `--computer-app` for additional
apps involved in a test. Computer Use is attached only to AGY `test` tasks.

The native MCP configuration lives inside `.crew/computer/.agents/` in that
worker's worktree. AGY receives this as an extra workspace using `--add-dir`.
StudentCrew registers both exact directories for AGY workspace trust so the
interactive worker loads the selected tools. The worker receives a short
startup prompt before the test brief so AGY can expose MCP tools that are
missing on the first interactive turn. If you turn automatic trust off,
review any prompts for both directories.
StudentCrew creates a fresh `.crew/computer` directory and stops dispatch if
that path already exists or `.crew` redirects outside the worktree.
This uses [AGY's workspace MCP discovery](https://antigravity.google/docs/settings?tab=cli#other-configuration-files).
Global MCP configuration and global approval defaults are not edited. Existing
AGY MCP servers may also load; this bridge governs only its own tools.

The worker observes app state, performs an action and observes again.
StudentCrew exposes named tools bound to the selected bundle IDs and uses a
fixed LCU operation for each one. `list_apps` returns the task's app list.
For a recognized low-risk LCU approval for the exact app and operation,
StudentCrew chooses **Allow once**. Other approval forms are declined. The
runtime's forbidden-app rules and macOS privacy settings still apply.

An idle controller is released after 60 seconds. The next action requires fresh
state. Defaults are 1000 app calls and 8 hours per bridge process. Direct
`computer serve` supports `--max-calls` and `--max-seconds`. Explicit native stop requests
end that bridge session. A disconnected or timed-out action is never retried
automatically, since it may already have happened.

The app limit applies to StudentCrew's MCP tools. Antigravity keeps its
configured shell and file permissions. LCU compatibility depends on your
installed ChatGPT app version. Check the [validation record](LIVE_RESULTS.md)
for verified flows.

## Simulator

Use `com.apple.iphonesimulator` for the standalone Simulator or
`com.apple.dt.Devices` for Xcode 27 Device Hub. Provide the simulator, build
and exact flow to test.

## Manual checks

- **Lock and unlock.** Use a disposable Calculator task and pause the worker
  before its next app view. Lock the Mac with Control–Command–Q, have the
  worker attempt to read Calculator, then unlock the Mac yourself. Record
  the actual tool response and verify that the worker reads a fresh app view
  before continuing.
- **Interrupt a worker.** Pause the worker before its next Calculator action
  and press Control–C in the Antigravity worker tab. Verify that the turn
  ends before the planned action. The automated suite separately checks
  how the bridge handles an explicit native Stop response from LCU.
