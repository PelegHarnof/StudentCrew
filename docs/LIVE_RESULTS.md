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
  failure and delivering them after rebinding.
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
  StudentCrew, and LCU read its window. Locked-screen recovery and explicit
  stop handling also have fixture coverage for the LCU-backed adapter.
- Allowance checks used provider-reported balances. The current Kiro reader
  reports an unknown balance when the existing CLI identity is unavailable.

The Kiro V3 launch arguments and automatic brief delivery have fixture
coverage. A no-prompt startup on Kiro CLI 3.8.1 displayed Claude Opus 5.5
and Trust All Tools. Its status bar settled on Medium after launch with
`--effort xhigh`. Running `/effort xhigh` in that session set XHigh. A signed-in
worker task still needs verification when Kiro credits are available.

## Remaining macOS release checks

- Exercise [locked-screen recovery and native Stop](COMPUTER_USE.md#manual-checks)
  in a disposable Calculator test.
- Restart the coordinator with a pending report. Run `crew rebind` and
  verify the report arrives once in the resumed chat.
- Run setup and launch the coordinator from a fresh macOS profile to check
  first-run installation, sign-in and permission prompts.
- Run one signed-in Kiro worker task when credits are available.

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
5. Follow the [remaining macOS checks](#remaining-macos-release-checks).
   Run `./bin/live-check --kiro` from a Herdr shell when your Kiro
   allowance is available.

[Setup](SETUP.md) · [Computer Use](COMPUTER_USE.md) · [CI workflow](../.github/workflows/ci.yml)
