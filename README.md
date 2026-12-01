# StudentCrew

**One conversation for your coding crew. Make practical use of your student AI allowances.**

[![CI](https://github.com/PelegHarnof/StudentCrew/actions/workflows/ci.yml/badge.svg)](https://github.com/PelegHarnof/StudentCrew/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-2E7D32)](LICENSE)

StudentCrew is a focused coding-agent crew for students, inspired by
[Kun Chen's firstmate](https://github.com/kunchenguid/firstmate) and powered by
[Herdr](https://herdr.dev). You talk to Codex; it delegates demanding work to
Kiro and routine builds, research, reviews and testing to Google Antigravity
(`agy`). Workers stay visible in their own terminal tabs, with a Git worktree
for each task.

The goal is to spend less time switching CLIs and watching tabs, and make better
use of the accounts and allowances you already have. Student offers are optional;
any eligible account with access to the configured tools can use the workflow.
StudentCrew is MIT-licensed and has no third-party runtime Python dependencies.
Each provider uses its own account, allowance and terms. StudentCrew delegates
tasks to Google's official Antigravity CLI using your existing sign-in. See
[Antigravity's delegation FAQ](https://antigravity.google/docs/faq/#can-i-use-antigravity-cli-headless-mode-from-another-harness-or-share-accounts)
and [student access](docs/STUDENT_OFFERS.md).

Read the [mission](MISSION.md) for the principles that guide the project’s scope.

**Early preview:** run from a source checkout. macOS has live workflow evidence;
Linux and native Windows have automated fixture coverage. Native Mac Computer
Use is experimental. See [validation and open gaps](docs/LIVE_RESULTS.md).

## What you get

| Capability | What it does |
| --- | --- |
| One coordinator, visible workers | Codex dispatches Kiro or AGY into separate Herdr tabs and Git worktrees. Opening this folder alone does not activate the coordinator workflow. |
| Automatic build review | A fresh AGY session reviews each build by default. Workers leave reports; you approve merges. |
| Updates while you type or step away | Worker notices use a separate authenticated Codex queue. Your unfinished input stays unsent; failed deliveries remain queued. [Details](docs/NOTIFICATIONS.md). |
| Kiro and AGY allowance checks | Built-in readers show remaining credits/windows and reset times. Known exhaustion blocks that dispatch; unknown usage stays unknown. **CodexBar is not required.** [Details](docs/QUOTAS.md). |
| Native Mac app QA with AGY | Use the installed OpenAI Computer Use controller for selected apps, including Simulator or Xcode Device Hub. AGY supplies reasoning; the bridge starts no Codex model. [Scope and setup](docs/COMPUTER_USE.md). |
| Catch up after being away | Ask “catch me up.” The coordinator reads local task summaries, reports, decisions and recent completions without consuming notifications. [Commands](docs/CLI.md). |
| Bounded report preservation | Cleanup retains small briefs/reports with a 128 MiB total cap. It stops if preservation cannot fit; extra evidence must be saved or explicitly discarded. [Details](docs/PRESERVATION.md). |
| Configurable routing | Plain-language routing and editable worker profiles, with ignored personal overrides. [Configuration](docs/CONFIGURATION.md). |

```mermaid
flowchart LR
    You --> Codex
    Codex --> Worker["Kiro or AGY · own tab and worktree"]
    Worker --> Report["Report · fresh AGY review for builds"]
    Report --> Queue["Watcher · separate message queue"]
    Queue --> Codex
    Codex --> Approval["Your merge approval"]
```

## Quick start

You need Python 3.11+, Git, Herdr, and signed-in `codex`, `kiro-cli` and `agy`
CLIs with access to your configured models.

```sh
git clone https://github.com/PelegHarnof/StudentCrew.git
cd StudentCrew
./bin/setup            # inspect installed tools; changes nothing
./bin/setup --install  # optional: show a plan, ask once, install missing tools
```

Setup reuses existing tools and does not sign you in. Sign in once with `codex`,
`kiro-cli login` and `agy`. Start `herdr`, then run this from a shell pane inside it:

```sh
./bin/coordinator
```

On native Windows, use `bin\setup.cmd` and `bin\coordinator.cmd` from the
checkout instead. [Setup and platform guidance](docs/SETUP.md) covers installers,
WSL and required CLI capabilities. A standalone wheel is not a supported runtime
installation.

Give the coordinator a project path and a concrete task:

> Work on `/absolute/path/to/my-app`. Investigate the failing login flow, fix it,
> and have AGY review the change. Ask me before merging.

The coordinator chooses a worker, dispatches it and ends its turn. You can keep
talking while it runs; reports wake the coordinator automatically. Changes stay
on local `crew/<task-id>` branches until you approve a merge. Workers do not push
or open PRs. The coordinator pushes only when authorized.

For the optional `crew` command from any directory, follow the
[Bash/Zsh or PowerShell shortcut guide](docs/SHORTCUT.md). Outside Herdr it opens
or attaches to the StudentCrew session; run `crew` again at its shell prompt to
launch the coordinator. An existing coordinator chat should be continued there.

## Native app testing

Tell the coordinator which build, apps and flows to test. For example:

> Test my Mac app's create/save/reopen flow with AGY. Use disposable documents,
> verify the contents after reopening, and save failures as evidence. You may
> run this test unattended. The app bundle ID is `com.example.MyApp`.

The coordinator attaches Computer Use only to the selected AGY test task. Native
macOS testing needs the installed OpenAI controller and signed launcher; verify
availability with `./bin/crew computer doctor`. This uses one general desktop
adapter, with no Playwright or mobile-specific MCP requirement.

**Live-tested:** Calculator input/results, and an iOS 27 SwiftUI app's button/reset
flow through Xcode 27 Device Hub. Device Hub can also interact with a paired
physical iPhone where Apple's requirements allow it; a physical-phone app flow
has not been verified here. The adapter is third-party interoperability, not an
official OpenAI integration. [Requirements, app scope and limits](docs/COMPUTER_USE.md).

## Permissions and local data

- Kiro's default profile uses `--trust-all-tools`. Ordinary AGY keeps tool
  approvals; `agy-unattended` skips them only for an explicitly authorized task.
- AGY folder trust applies to exact crew worktrees. Codex retains its own sandbox.
  A Git worktree is not a sandbox for workers. [Permission configuration](docs/CONFIGURATION.md).
- Task records, quota caches and bounded text archives stay in ignored `state/`.
  Worktrees default to `~/.studentcrew/worktrees`; evidence stays in their ignored
  `.crew/` folders until preserved or explicitly discarded. [Storage behavior](docs/PRESERVATION.md).
- App screenshots and task content may reach the selected provider during a
  test. Never put credentials or private captures in public issues. [Security and privacy](SECURITY.md).

## Status and known limits

| Environment | Evidence |
| --- | --- |
| macOS (Apple Silicon) | Live crew workflow, quota reads, native app and Simulator checks; automated CI |
| Linux (Ubuntu) | Automated setup/runtime fixtures; no live agent workflow yet |
| Windows via WSL 2 | Linux route provided; no separate end-to-end run yet |
| Native Windows | Experimental; automated fixtures and launchers, no live agent workflow yet |

Draft preservation and unattended wake-up passed live. Isolated native-server
restart/recovery passed; a full interactive Herdr coordinator restart and the
original paired-scout scenario after the readiness fix remain unverified live.
Kiro's first trust-all confirmation still needs handling in its tab. Clean-machine
installs have not been exercised with real installers.

[Validation evidence](docs/LIVE_RESULTS.md) distinguishes real runs from fixtures.
[Release notes](CHANGELOG.md) describe changes; [release preparation](docs/RELEASING.md)
records remaining gates and the source-checkout distribution model.

## Development and documentation

```sh
python3 -m pip install -e '.[dev]'
python3 -m pytest -q
python3 tools/check_repo.py
```

The automated suite uses fake tools and temporary repositories; it needs no
provider login and spends no model allowance. Live checks are separate.

[Documentation index](docs/README.md) · [Contributing](CONTRIBUTING.md) ·
[Report a bug](https://github.com/PelegHarnof/StudentCrew/issues) · [Security](SECURITY.md)

## Credits and license

- **Kun Chen — [firstmate](https://github.com/kunchenguid/firstmate):** inspiration
  for the single coordinator and visible crew, plus the setup detect/plan/consent
  approach. [no-mistakes](https://github.com/kunchenguid/no-mistakes) informed the
  validation workflow. StudentCrew is an independent, narrower implementation.
- **Keli Wen — [agy-staff](https://github.com/keli-wen/agy-staff):** inspiration
  for delegating research, implementation and review to Antigravity.
- **[Herdr](https://github.com/herdrdev/herdr) and its contributors:** the terminal
  runtime, agent detection, lifecycle state and messaging that StudentCrew uses.
- **Peter Steinberger and the [CodexBar](https://github.com/steipete/CodexBar)
  contributors:** provider formats and quota-reading techniques adapted for the
  built-in Kiro/AGY readers. The CodexBar application is not required.
- **Songkeys — [claude-codex-computer-use](https://github.com/songkeys/claude-codex-computer-use):**
  the signed-launcher and native-controller MCP interoperability technique adapted
  for StudentCrew's scoped AGY test bridge.
- **OpenAI, AWS/Kiro, Google and Anthropic:** the separate tools and models used by
  the configured workflow. OpenAI's installed Computer Use applications are not
  redistributed and retain their own terms.

Original StudentCrew code is copyright Peleg Harnof and available under the
[MIT license](LICENSE). Adapted MIT-licensed components retain their upstream
notices; see [source pins, changes and licenses](third_party/README.md). Credits
identify sources and inspiration, not endorsement or affiliation.
