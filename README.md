# StudentCrew

**One conversation for your coding crew.**

StudentCrew lets you delegate coding work from Codex to Kiro CLI and Google
Antigravity. Workers run in visible [Herdr](https://herdr.dev) tabs, and each
task gets a Git worktree. A builder and its reviewer use separate tabs and share
the task's worktree.

It’s built around the AI accounts you already have, including
[student plans](docs/STUDENT_OFFERS.md). Each provider uses its own account and
allowance.

## Quick start

You'll need Python 3.11+, Git, Herdr, Codex CLI, Kiro CLI 3, and the Antigravity
CLI. The [setup guide](docs/SETUP.md) covers platform support and installation.

```sh
git clone https://github.com/PelegHarnof/StudentCrew.git
cd StudentCrew
./bin/setup
```

Use `./bin/setup --install` to review and install missing tools. Sign in with
`codex`, `kiro-cli login`, and `agy`. Open Herdr, then run this in a shell pane:

```sh
./bin/coordinator
```

Give the coordinator a project path and a task. For example, “In
`/path/to/my-app`, fix the login failure, have Antigravity review it, and ask me
before merging.”

Kiro opens in a local V3 session with Claude Opus 5.5. When the coordinator hands work to Kiro, enable
`/autonomous on` in the Kiro tab and tell the coordinator when Kiro confirms it.
The coordinator then sends the task. See [setup and permissions](docs/CONFIGURATION.md#kiro-autonomous-mode).
On native Windows, use `bin\setup.cmd` and `bin\coordinator.cmd`.

## What you can do

- **Delegate from one conversation.** Use Kiro for substantial builds and
  Antigravity for smaller changes, research, testing, and review.
- **Get an automatic second review.** Antigravity reviews builds by default.
  The coordinator brings back the result and asks before merging.
- **Step away and catch up.** Worker reports wake the coordinator. Ask “catch me
  up” for completed work, open tasks, and decisions.
- **Check allowances.** StudentCrew shows available Kiro and Antigravity usage
  when the provider data is available. [Allowance checks](docs/QUOTAS.md).
- **Test Mac apps with Antigravity.** AGY can use the installed Codex Computer
  Use controller to interact with your selected Mac apps, including Simulator.
  The integration adapts Songkeys’ bridge.
  [Computer Use guide](docs/COMPUTER_USE.md) · [Upstream bridge](https://github.com/songkeys/claude-codex-computer-use).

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
[CodexBar](https://github.com/steipete/CodexBar) and the Computer Use bridge from
[Songkeys](https://github.com/songkeys/claude-codex-computer-use).

[MIT license](LICENSE) · [Upstream notices](third_party/README.md) · [Mission](MISSION.md)
