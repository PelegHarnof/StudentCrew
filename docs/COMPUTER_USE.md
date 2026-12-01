# Native Mac app testing with AGY

The experimental bridge connects AGY to the already-installed OpenAI macOS
Computer Use controller. It uses the signed launcher technique from
[Songkeys' MIT bridge](https://github.com/songkeys/claude-codex-computer-use), but adds per-task app selection,
fresh-state checks and finite budgets. It does not start Codex chat/exec or a
Codex model. AGY handles reasoning on its own allowance. A Codex coordinator still
uses its allowance to dispatch and discuss results.

The upstream technique and retained MIT notice are documented in
[source acknowledgements](../third_party/README.md). The installed OpenAI
applications are separate proprietary prerequisites and are not redistributed.
This bridge is experimental third-party interoperability, not an official
OpenAI integration or a promise of availability on every account or desktop app.

## Use

In the ChatGPT desktop app on your Mac, select Codex and enable **Settings →
Computer use → Any App**. Grant Screen Recording and Accessibility when
macOS asks. Keep the Mac awake and unlocked while StudentCrew runs app tests.
See [OpenAI’s Computer Use setup](https://learn.chatgpt.com/docs/computer-use#set-up-computer-use).

Check that the controller starts.

```sh
./bin/crew computer doctor
```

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
StudentCrew creates a fresh `.crew/computer` directory and stops dispatch if
that path already exists or `.crew` redirects outside the worktree.
This uses [AGY's workspace MCP discovery](https://antigravity.google/docs/settings?tab=cli#other-configuration-files).
Global MCP configuration and global approval defaults are not edited. Existing
AGY MCP servers may also load; this bridge governs only its own tools.

The worker observes app state, performs an action and observes again. The bridge
exposes only known app tools with the selected bundle IDs. `list_apps` returns
the task's app list, not recent app history. An exact native app-use consent may
be accepted for an app already selected by the owner. Unknown forms, other apps
and requests to change privacy settings are declined. OS permissions and the
native controller's forbidden-app restrictions still apply.

An idle controller is released after 60 seconds. The next action requires fresh
state. Defaults are 1000 app calls and 8 hours per bridge process. Direct
`computer serve` supports `--max-calls` and `--max-seconds`. Explicit native stop requests
end that bridge session. A disconnected or timed-out action is never retried
automatically, since it may already have happened.

This is an app-scoping policy for the adapter, **not an OS sandbox for AGY**.
Workers keep their existing shell/file permissions. The controller launches
outside the Codex tool sandbox through its signed launcher. Its internal API
can change; `computer doctor` verifies availability, not every app workflow.

## Simulator and physical iPhone

Use the same general desktop controller; no mobile-specific MCP is required.

- Simulator: use `com.apple.iphonesimulator` for the standalone Simulator or
  `com.apple.dt.Devices` for Xcode 27 Device Hub. Provide the simulator, build
  and exact flow to test.
- Physical iPhone: Xcode's **Device Hub** (`com.apple.dt.Devices`) can show and
  interact with a paired device through **View Screen**. This is distinct from
  macOS iPhone Mirroring. Provide the intended device, app and test flow. Pairing,
  device availability, OS versions and Apple's interaction restrictions apply.

Apple documents the feature in
[Interacting with your app in Device Hub](https://developer.apple.com/documentation/xcode/interacting-with-your-app-in-device-hub).
Pair the phone and run the intended build from Xcode before starting the test.
