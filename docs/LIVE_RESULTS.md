# Validation results

What has been verified, where, and how. "Live" means real Herdr and real signed-in agents; "fixture" means the automated suite with a fake Herdr, temporary Git repositories and no agents.

Live-workflow baseline: commit `687ecc3` (version 0.2.0). For the October 22 shortcut and portability audit, see [PORTABILITY.md](PORTABILITY.md).

## Queued notifications — November 4, 2026

The launched Herdr coordinator passed automatic report-ready wake-up after a
20.005-second scout delay. The owner confirmed an unfinished draft stayed
unchanged and unsent. Each of two completed individual scouts produced exactly
one report-ready notice, and the outbox was empty. Same-session rebinding passed.

That run also found two premature no-report alerts and a paired scout that could
not start in a new shell pane. The runtime now waits for a fresh report, gives
missing reports a grace period, recognizes late reports, and retries only an
unoccupied new pane's explicit shell-readiness refusal. Regression fixtures cover
these paths, stale reports after follow-up, and close completions after starting
a fresh watcher process. The exact original Herdr paired-scout scenario has not
been rerun live after the fix.

A separate real authenticated Codex server test delivered two notices together,
stopped its server, confirmed a later notice stayed in the outbox, resumed the
same persisted test chat on a new server, and delivered the retained notice with
the new token/binding. The user's coordinator and watcher were not retargeted.
This validates native transport recovery; it is not a complete interactive
Herdr coordinator restart test.

## Built-in readers, preservation and Computer Use — November 4, 2026

- **Local automated suite: 72 passed, 3 skipped.** Includes usage-format validation,
  guarded Kiro V2 fallback, read-only credential discovery, redirect rejection,
  sanitized caches, exhausted-allowance dispatch refusal, immutable report
  archives, capacity refusal before cleanup, retained evidence, scoped app tools,
  native consent matching, budgets and disconnect/stop handling.
- **Live AGY usage:** returned Gemini and Claude/GPT weekly and five-hour windows,
  using the structured built-in command without a model turn.
- **Live Kiro usage:** the guarded V2 built-in command returned the included
  balance and reset date when the direct API identity was unavailable. The
  check used the CLI's usage command.
- **Native controller:** directly entered `2+2` in Calculator and observed `4`.
- **Real AGY through MCP:** entered `7+5` in Calculator and observed `12`. Stream
  records contain successful native `get_app_state`, `press_key` and `type_text`
  calls and a final PASS. The controller launched no Codex model. AGY supplied
  the test reasoning and used its allowance.
- **Xcode 27.1 Device Hub:** exact localized app consent and native app-state
  retrieval passed. No physical-phone app flow is claimed from that check.
- **iOS 27.0 simulator through Device Hub:** built a disposable SwiftUI counter
  app and created a dedicated iPhone 17 simulator. AGY selected only that device,
  observed `Count: 0`, clicked Add one twice, verified `Count: 2`, clicked Reset
  and verified `Count: 0`, using native MCP app tools. Successful tool records and
  a final PASS were retained. The owned simulator was shut down and deleted.
- **Packaging:** built the wheel in an isolated build environment and verified
  both upstream MIT license files are included. Runtime Python dependencies
  remain empty.
- **Check-only setup:** Python 3.13.3, Git 2.52.0, Herdr 0.9.5, Codex CLI 0.166.0,
  Kiro CLI 2.33.0 and AGY 1.5.0 passed installed capability probes.

Fixtures run without accounts or model requests. Live checks are separate.

## Release preparation — November 4, 2026

The documentation and archive checks add four fault-injection tests, bringing
the local suite to **76 passed, 3 skipped**. The repository check validates
tracked Markdown links/anchors, version agreement, default queued delivery,
worker-profile structure and required license files. Archive checks require the
runtime source inputs, reject untracked/private content and verify retained
license bytes in both source and wheel candidates.

A checksum-verified Gitleaks 8.30.1 scan found no leaks in the then-current 30
reachable commits or the tracked working-tree export. Both adapted MIT notices
matched their pinned upstream revisions byte-for-byte. This scan covers secrets
that the scanner recognizes. Review Git author metadata separately before publication.

Repository-quality CI repeats these checks on candidate changes. Source/wheel
building validates packaging; it does not replace a clean-machine setup run.

## Review follow-up — November 6, 2026

On `c84e9b2`, 83 local tests passed with 3 platform-specific skips. An isolated
Herdr 0.9.5 session with a disposable shell process verified worker shutdown,
report archiving and worktree removal. Source and wheel checks passed. GitHub
Actions returned `startup_failure` before creating any jobs for that commit.
[Automatic run](https://github.com/PelegHarnof/StudentCrew/actions/runs/42173428627) ·
[Manual retry](https://github.com/PelegHarnof/StudentCrew/actions/runs/42173342165)

## Platform matrix

| Environment | Fixture tests (CI) | Check-only setup (CI) | Live agent workflow | `setup --install` on a clean machine |
| --- | --- | --- | --- | --- |
| macOS (Apple Silicon) | Passed | Runs | Passed | Not run (fake tools only) |
| Linux (Ubuntu) | Passed | Runs | Not run | Not run |
| Windows via WSL 2 | Not in CI | Not in CI | Not run | Not run |
| Native Windows (experimental) | Passed | Runs | Not run | Not run |

CI runs on every push to `main`, `slim` and `crew/**` branches and on pull requests:
the suite on Ubuntu, macOS and Windows with Python 3.11 and 3.13, syntax and
launcher checks, plus a repository-quality job for documentation, artifacts and
history scanning. The six-job runtime matrix passed on `5a39119` in
[run 41958521357](https://github.com/PelegHarnof/StudentCrew/actions/runs/41958521357).
Fixture CI does not show that a real installation or a live agent works on
those systems.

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

- **Interactive coordinator restart:** native server resume/recovery passed in isolation, but a complete Herdr UI restart has not been exercised.
- **Worker startup:** the shell-readiness retry passed fixtures; the exact failed paired-scout live scenario has not been rerun.
- **Trust-all confirmation:** StudentCrew does not detect kiro-cli's confirmation screen.
- **Live-check script:** the current `bin/live-check` (unique agent names, scratch repositories under `state/`, blocked tabs kept open) passed syntax and fixture checks but has not been rerun end to end.
- **Live multi-project work:** two-project `crew merge` was verified only with a fake Herdr.
- **Clean installs and other platforms:** `bin/setup --install` has run only against fake tools and installers. No live agent workflow has run on Linux, WSL 2 or native Windows.
