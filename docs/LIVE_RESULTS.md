# Validation results

What has been verified, where, and how. "Live" means real Herdr and real signed-in agents; "fixture" means the automated suite with a fake Herdr, temporary Git repositories and no agents.

Live-workflow baseline: commit `687ecc3` (version 0.2.0). For the October 22 shortcut and portability audit, see [PORTABILITY.md](PORTABILITY.md).

## Queued notifications — November 4, 2026

The new launcher gives the coordinator a dedicated authenticated local Codex server, and notifications default to its separate message queue. Local fixture checks passed: **37 passed, 3 skipped**. Fake Codex processes verified Herdr environment transfer, connection-token handling, exit cleanup, exact queue targeting, failure retention, and rebinding without consuming pending notices. The installed Codex CLI passed the new help/capability probes. No real Codex server, worker, provider quota read, or notification live test ran for these checks.

Automatic unattended wake-up and preservation of an unfinished terminal draft are still **unverified live**. Run the [notification check](NOTIFICATIONS.md) after launching the coordinator in Herdr and explicitly requesting testing. The earlier live workflow evidence below predates this transport change.

## Platform matrix

| Environment | Fixture tests (CI) | Check-only setup (CI) | Live agent workflow | `setup --install` on a clean machine |
| --- | --- | --- | --- | --- |
| macOS (Apple Silicon) | Passed | Runs | Passed | Not run (fake tools only) |
| Linux (Ubuntu) | Passed | Runs | Not run | Not run |
| Windows via WSL 2 | Not in CI | Not in CI | Not run | Not run |
| Native Windows (experimental) | Passed | Runs | Not run | Not run |

CI runs on every push to `main`, `slim` and `crew/**` branches and on pull requests: the 13 existing tests on Ubuntu, macOS and Windows with Python 3.11 and 3.13, shell and PowerShell syntax checks, a read-only process-liveness probe, `crew --version` and a check-only setup run. [Run 39680774159](https://github.com/PelegHarnof/StudentCrew/actions/runs/39680774159) passed all six jobs on `687ecc3`. Fixture CI does not show that a real installation or a live agent works on those systems.

## Live checks (macOS)

| Check | Result |
| --- | --- |
| `crew doctor` inside Herdr | Passed (Herdr 0.9.5; configured CLIs found) |
| AGY and Kiro each create a requested file through Herdr (`bin/live-check` flow) | Passed, with prompts answered by hand; this predates automatic worktree trust and Kiro's trust-all default |
| Coordinator runs crew commands | Passed once Codex was granted worktree and Herdr socket access; its default sandbox denied them |
| Worker completion wakes the coordinator | Passed, including after the merge of `687ecc3` with a freshly started watcher |
| Build → automatic AGY review → approved `crew merge` → `crew done` on real tasks | Passed |
| Automatic AGY worktree trust | Passed: the agent reached ready with no folder-trust dialog; AGY tool approvals unchanged |
| Kiro with `--trust-all-tools` | Works after kiro-cli's one-time confirmation; the first launch stops at that screen while Herdr reports the agent ready |

## Not yet verified

- **Draft safety:** the new default queue route awaits its live check. An earlier attempt with the prior notification setup was inconclusive.
- **Worker start failure:** an early worker failed to start with "pane not an available shell". Later workers started normally; the cause was not identified.
- **Trust-all confirmation:** StudentCrew does not detect kiro-cli's confirmation screen.
- **Live-check script:** the current `bin/live-check` (unique agent names, scratch repositories under `state/`, blocked tabs kept open) passed syntax and fixture checks but has not been rerun end to end.
- **Live multi-project work:** `crew rebind` against a restarted coordinator and two-project `crew merge` were verified only with a fake Herdr.
- **Clean installs and other platforms:** `bin/setup --install` has run only against fake tools and installers. No live agent workflow has run on Linux, WSL 2 or native Windows.
