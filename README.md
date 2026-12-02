# StudentCrew

**One conversation for your coding crew.**

StudentCrew lets you delegate coding work from Codex to Kiro CLI and Google
Antigravity. Workers run in visible [Herdr](https://herdr.dev) tabs, and each
task gets a Git worktree. A builder and its reviewer use separate tabs and share
the task's worktree.

It’s built around the AI accounts you already have, including
[student plans](docs/STUDENT_OFFERS.md). Each provider uses its own account and
allowance.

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

You'll need Python 3.11+, Git, Herdr, Codex CLI, Kiro CLI 3, and the Antigravity
CLI. The [setup guide](docs/SETUP.md) covers platform support and installation.

```sh
git clone https://github.com/PelegHarnof/StudentCrew.git
cd StudentCrew
./bin/setup            # Check installed tools without making changes
./bin/setup --install  # Optional: review the plan and install missing tools
```

Sign in with `codex`, `kiro-cli login`, and `agy`. Open Herdr, then run this in
a shell pane:

```sh
./bin/coordinator
```

Give the coordinator a project path and a task. On native Windows, use
`.\bin\setup.cmd` and `.\bin\coordinator.cmd`.

For the optional `crew` shortcut in Zsh or Bash, run `./bin/install-alias` and
follow the activation instructions. Use `crew` to open or attach to StudentCrew
in Herdr, then run `crew` from its shell to start the coordinator.
[Shell shortcut guide](docs/SHORTCUT.md).

StudentCrew requests Claude Opus 5.5 at XHigh effort for Kiro and Gemini 4
Hydrogen at High effort for Antigravity. Antigravity requests Auto mode.
Tell the coordinator to change the model or effort for future workers.
[Model and permission settings](docs/CONFIGURATION.md).

## What you can do

- **Delegate from one conversation.** Use Kiro for substantial builds and
  Antigravity for smaller changes, research, testing, and review.
- **Get an automatic second review.** Antigravity reviews builds by default.
  The coordinator brings back the result and asks before merging.
- **Step away and catch up.** Type `$summary` in the coordinator for completed
  work, open tasks, and decisions. [Catch-up commands](docs/CLI.md#catch-up).
- **Check allowances.** StudentCrew shows available Kiro and Antigravity usage
  when the provider data is available. [Allowance checks](docs/QUOTAS.md).
- **Give Antigravity workers Computer Use.** Enable Codex Computer Use for an
  AGY task through LCU, with access to the Mac apps you select.
  [Computer Use guide](docs/COMPUTER_USE.md) · [LCU](https://github.com/amontlabs/lcu).

## Platform support

StudentCrew runs from a source checkout. The core workflow has been exercised
live on Apple Silicon macOS. Linux and native Windows are covered by automated
fixtures. Native Windows and Mac Computer Use are experimental.
[Validation and support details](docs/LIVE_RESULTS.md).

## Documentation

[Setup](docs/SETUP.md) · [CLI reference](docs/CLI.md) ·
[Permissions and local data](docs/CONFIGURATION.md) ·
[Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) ·
[All guides](docs/README.md)

## Credits

[Kun Chen’s firstmate](https://github.com/kunchenguid/firstmate) inspired the
single-conversation workflow. [Herdr](https://github.com/herdrdev/herdr) provides
the visible worker tabs. StudentCrew adapts allowance-reading techniques from
[CodexBar](https://github.com/steipete/CodexBar) and uses
[LCU](https://github.com/amontlabs/lcu) for optional Computer Use with Antigravity.

[MIT license](LICENSE) · [Upstream notices](third_party/README.md) · [Mission](MISSION.md)
