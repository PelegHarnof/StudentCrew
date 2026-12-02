# Validation

GitHub Actions runs the automated suite on macOS, Linux, and native Windows
using Python 3.11 and 3.13. The suite uses temporary Git repositories and
simulated agents. The repository job checks documentation, configuration,
source and wheel contents, license notices, and Git history for common secrets.

| Environment | Coverage |
| --- | --- |
| macOS (Apple Silicon) | Automated fixtures and live crew workflow |
| Linux (Ubuntu) | Automated fixtures and launcher checks |
| Windows via WSL 2 | Linux setup route |
| Native Windows | Automated fixtures and launcher checks. Experimental |

## Live macOS checks

- A builder completed a task, an Antigravity worker reviewed it in a separate
  tab, and the coordinator merged the approved change.
- Antigravity CLI 1.5.21 displayed Auto mode in the interactive terminal.
  A separate headless `agy -p` probe showed that the CLI checked the Auto
  rollout flag before restoring sign-in, printed its fallback warning, then
  set Auto after silent authentication. The warning alone did not establish
  the effective mode. See [Google's mode guide](https://antigravity.google/docs/cli/modes/)
  and the [upstream report](https://github.com/google-antigravity/antigravity-cli/issues/1787).
- Worker reports woke the coordinator without submitting its unfinished draft.
  A separate local-server test verified retaining notices through a connection
  failure and delivering them after rebinding. In a live Herdr test, two worker
  notices queued while the coordinator was closed. Both arrived once in the
  resumed session after rebinding, and the queue drained.
- Antigravity CLI 1.5.21 and LCU 0.16.0 verified Calculator input and read
  `12` from its display, then exercised a disposable iOS 27 SwiftUI app through
  Xcode Device Hub. The test observed the counter change from `0` to `1` and
  reset to `0`. These headless runs allowed only the needed MCP actions in
  their session settings and produced the CLI warning described above.
- The interactive Herdr coordinator launched a Calculator test in a disposable
  worktree. AGY opened LCU on its test turn, cleared the display, clicked `7`
  and verified the displayed value. The watcher delivered the report while an
  unsent draft stayed in the coordinator input. The live coordinator also ran
  `$summary`, and shell checks changed and reset the packaged AGY effort.
  `crew done` preserved the worktree when it contained screenshots.
- An AppKit build running outside the Spotlight index was discovered by
  StudentCrew, and LCU read its window.
- While the Mac was locked, LCU could not read Calculator's window and
  returned `cgWindowNotFound`. After unlock, the same worker read a fresh
  app view and verified `28,361` on the Calculator display. An explicit
  locked-screen response has separate fixture coverage.
- Control–C interrupted an Antigravity worker in Herdr before its next
  Calculator action. The adapter's automated tests verify that an explicit
  native Stop response closes the Computer Use session.
- Allowance checks used provider-reported balances. The current Kiro reader
  reports an unknown balance when the existing CLI identity is unavailable.

The Kiro V3 launch arguments and automatic brief delivery have fixture
coverage. A direct Kiro launch with the packaged arguments in a disposable
directory confirmed Claude Opus 5.5 at XHigh. This check covered startup.

## Try the current checkout on a Mac

1. From a terminal in the checkout, run `./bin/setup` and
   `./bin/crew computer doctor`. Open a Herdr shell and run `./bin/coordinator`.
2. Use `./bin/crew models` in a shell to see the worker defaults. Ask the
   coordinator to change future Antigravity workers to XHigh. Check the
   updated value and use `./bin/crew models --agent agy --reset` to restore the
   packaged High setting. Inspect Kiro's model and effort without starting it.
3. Open Calculator. In the coordinator, ask to create a disposable Git repo
   and to test `7 + 5 =` in Calculator through `com.apple.calculator`.
   Use the regular `agy` profile and review any tool prompts in its Herdr
   tab. If Codex asks to register the test folders in the local AGY settings,
   review those exact paths. Have the worker read the result from Calculator.
4. While the worker runs, type a recognizable draft in the coordinator and
   leave it unsent. Check that the worker notice is separate and the draft
   remains in the input. Afterward, send `$summary` to see the finished task.
   The [notification guide](NOTIFICATIONS.md#live-check-when-requested) covers
   restarting and rebinding a coordinator.
5. To exercise a signed-in Kiro worker, run `./bin/live-check --kiro` from
   a Herdr shell when your Kiro allowance is available.

[Setup](SETUP.md) · [Computer Use](COMPUTER_USE.md) · [CI workflow](../.github/workflows/ci.yml)
