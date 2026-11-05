# StudentCrew

**A focused coding-agent crew for students, powered by Herdr.**

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-2E7D32)](LICENSE)

StudentCrew is inspired by [Kun Chen's firstmate](https://github.com/kunchenguid/firstmate) and its single-coordinator, visible-crew workflow. It runs on [Herdr](https://herdr.dev).

Many students have access to several AI coding tools through eligible student offers or promotions, each with its own allowances and web or terminal interfaces. In practice, switching between separate CLIs and watching multiple tabs takes attention, and available usage often sits idle. StudentCrew organizes these tools into a focused crew managed from a single conversation: you talk to Codex as coordinator, which delegates tasks to Kiro and AGY, collects their reports, and checks with you before merging. Each worker runs in a visible Herdr tab and its own Git worktree, cutting down on context switching so students can make practical use of their existing tools and allowances.

StudentCrew's code is free under the MIT license and has no third-party runtime Python dependencies. The coordinated agents are separate products: you supply your own accounts, and their access, models and limits depend on individual vendor plans and eligibility (see [docs/STUDENT_OFFERS.md](docs/STUDENT_OFFERS.md)).

## How it works

| Role | Agent (default model) | Work |
| --- | --- | --- |
| Coordinator | Codex | Plans, delegates, checks results and talks to you |
| Builder | Kiro (Claude Opus 5.5) | Difficult implementation and second opinions |
| Staff | AGY (Gemini 3.8 Flash High) | Small builds, research, reviews and end-to-end testing |
| Runtime | [Herdr](https://herdr.dev) | Terminals, agent state, prompts and completion events |

```mermaid
flowchart LR
    You --> Codex
    Codex --> Worker["Kiro or AGY · own worktree"]
    Worker --> Review["Fresh AGY review · builds"]
    Review --> Watcher["Local watcher"]
    Watcher --> Codex
```

- Each worker gets a written brief and finishes with a report; the coordinator reads reports, not terminal output.
- Every build is reviewed automatically by a fresh AGY session before the coordinator sees it.
- Changes stay on a local `crew/<task-id>` branch until you approve the merge. Workers never push or open PRs.
- A local Python watcher notifies the coordinator when a worker finishes or needs attention.
- Worker updates use Codex's message queue through the coordinator's own authenticated local connection, separately from your input. Delivery failures stay queued for retry. The launcher starts and stops this connection for you; see [notification setup and live checks](docs/NOTIFICATIONS.md).
- Routing is plain-language rules in [config/routes.md](config/routes.md); models and launch arguments are in [config/agents.json](config/agents.json). Personal overrides go in the ignored `config/agents.local.json`.
- Task state lives in the ignored `state/` and `.crew/` directories; worktrees default to `~/.studentcrew/worktrees`.

## Quick start

You need Python 3.11+, Git, Herdr, and the `codex`, `kiro-cli` and `agy` CLIs signed in to your own accounts.

```sh
git clone https://github.com/PelegHarnof/StudentCrew.git
cd StudentCrew
./bin/setup            # check only: no downloads or changes
./bin/setup --install  # show a plan, ask once, install only what is missing
```

Setup reuses tools you already have and never upgrades or replaces them; it does not sign you in. On native Windows use `bin\setup.cmd`. Details and install sources: [docs/SETUP.md](docs/SETUP.md).

Sign in once (`codex`, `kiro-cli login`, `agy`), start `herdr`, and from a shell pane inside Herdr run:

```sh
./bin/coordinator
```

Then describe the work in plain language, for example:

> Investigate the failing login flow in my app and report what needs fixing.

The coordinator picks a worker, dispatches it and ends its turn; you can keep talking to it meanwhile. When the work is done it summarizes the result and asks before merging. You don't need to run crew commands yourself; the coordinator uses them as described in [docs/COORDINATOR.md](docs/COORDINATOR.md). Run StudentCrew from this checkout; a standalone wheel install is not supported.

When you return after being away, ask the coordinator to **"catch me up"**. It can run `./bin/crew summary` to show blocked work, reports ready, reviewed changes awaiting your approval, running tasks, and recent merges or closures. The command reads local records without calling models, sending messages, or consuming queued updates. It includes every open task and defaults to a 24-hour window for recent activity; use `--hours 168` for a week and `--limit 20` for longer lists. A finished review is shown as approved only when its available report explicitly says `Verdict: approve`. This is a shell command, not a registered `/summary` slash command in Codex. New cleanups retain reports; older deleted reports cannot be recovered automatically.

### Usage checks and Mac app testing

`./bin/crew quota` reads Kiro's included credits and AGY's model-group windows. It uses the same provider techniques as CodexBar in a small built-in Python reader; **CodexBar is not required**. Before dispatch, a known exhausted allowance stops that worker from starting. Unavailable usage is labeled unknown, and choosing another worker remains explicit. No token telemetry or Codex usage tracking is collected. See [usage details](docs/QUOTAS.md).

AGY can test native Mac apps through the installed OpenAI Computer Use controller. Select the exact apps for each test:

```sh
./bin/crew computer doctor
./bin/crew spawn calculator-check --agent agy-unattended --kind test \
  --repo /absolute/path/to/project --computer-app com.apple.calculator \
  --task 'Use Calculator to check 7+5 displays 12. Report exact steps and results.'
```

The example skips AGY approvals for that task; use it only for authorized unattended testing. Ordinary `agy` keeps its approvals. The bridge starts no Codex model. AGY supplies the decisions using its own allowance; the coordinator still uses Codex for coordination. Mac apps, Simulator and Xcode Device Hub use the same app controller. Device Hub can expose a paired physical iPhone's screen where Apple's requirements allow it. See [Computer Use setup, scope and limits](docs/COMPUTER_USE.md).

### Optional: type `crew` from anywhere

On macOS, Linux or WSL 2 with Zsh or Bash, install just one alias from your StudentCrew checkout:

```sh
./bin/install-alias
```

The installer adds `crew` to your shell configuration and prints the `source` command to activate it in your current terminal. Run that command, or open a new terminal. Use `./bin/install-alias --shell zsh` or `--shell bash` if your login shell differs from the one you use. Bash users whose login profile does not load `~/.bashrc` must source that file there. Normal setup never installs this shortcut.

On **native Windows**, from PowerShell in the checkout, run:

```powershell
.\bin\install-alias.ps1
```

Run the printed activation command, or open a new PowerShell window. This installs a function named `crew` in your current user's all-hosts PowerShell profile. It preserves an existing profile as `<profile>.studentcrew.bak` and saves the updated profile as UTF-8 with BOM for Windows PowerShell compatibility. UTF-8 and BOM-marked UTF-16 profiles are accepted; convert other encodings first. Windows PowerShell 5.1 and PowerShell 7 use separate profiles; install it in each edition you use. If script execution is disabled, enable local scripts according to your machine's policy; managed machines may require administrator help. The shortcut supports PowerShell; cmd.exe, Fish and other shells need their own shell configuration. WSL users should use the Bash/Zsh installer inside WSL, with Linux copies of the tools.

Then, from any directory:

```sh
crew
```

- **Outside Herdr:** opens or attaches to a dedicated persistent Herdr session named `studentcrew`. A new session starts from the StudentCrew checkout. In its shell, run `crew` again to start the Codex coordinator.
- **In a Herdr shell:** starts the coordinator in the StudentCrew checkout automatically. Type your request once Codex opens.
- **With arguments**, such as `crew status` or `crew doctor`: runs the existing StudentCrew CLI. It does not open a session; commands that need Herdr still require a Herdr pane.

An existing session resumes its tabs and running agents; attaching does not reset their directories or start a second coordinator. If Codex is already open, continue that conversation. Run `crew` only at a shell prompt, not in an agent's chat input. Keep the checkout at its installed path. To uninstall, remove the StudentCrew comment and `alias crew=...` line from `~/.zshrc` (or `$ZDOTDIR/.zshrc`) or `~/.bashrc`, then run `unalias crew` in the current shell. On PowerShell, remove the comment and `function global:crew ...` line from the profile printed during installation, then run `Remove-Item Function:\crew`. The installers refuse to replace a `crew` definition they recognize in that profile; also check for conflicting definitions in other loaded profiles.

### Where your work is saved

The launcher explicitly selects the coordinator role and its instructions. Opening the checkout for development follows only its project rules; it does not start the coordinator workflow. This does not put other projects inside StudentCrew. The shortcut handles that directory change for you.

| Material | Default location |
| --- | --- |
| StudentCrew configuration and coordinator instructions | This checkout's `config/` and `docs/COORDINATOR.md`; `AGENTS.md` holds repository rules |
| Task records and watcher state | This checkout's ignored `state/` directory |
| Worker code and research files | Separate Git worktrees under `~/.studentcrew/worktrees/<project>-<task-id>/` |
| Worker briefs, reports and evidence | The worker's ignored `.crew/` directory inside its worktree |
| Brief/report text retained before cleanup | This checkout's ignored `state/archives/`, capped at 128 MiB by default |
| Approved code changes | Merged into the target project's recorded branch in its own repository |

Tell the coordinator which project to work on, including its absolute path. It passes that repository to workers. A worktree contains project files, not only messages. Research destinations depend on the task brief; ask for lasting research to be saved in the target project's research folder. Cleanup saves small briefs and reports before removing a worktree, so `crew report <id>` still works afterward. It does not copy projects, dependencies, videos or screenshots. Extra `.crew` evidence blocks normal cleanup until you move it to permanent storage or explicitly discard it with `--force`. If the text archive reaches its cap or a report exceeds 256 KiB, cleanup stops and keeps the worktree. Nothing is auto-deleted to make room. `crew archives` shows storage; [preservation details](docs/PRESERVATION.md) explain configuration. `CREW_HOME` and `CREW_WORKTREES` override state/configuration and worktree locations. Provider chat history follows each provider's own storage rules; task records are not a complete chat archive.

## Platforms

| Environment | Status |
| --- | --- |
| macOS | Full workflow tested with real agents (Apple Silicon) |
| Linux | Setup and launchers; CI fixture tests only, no live agent run yet |
| Windows via WSL 2 | Recommended Windows route; not yet run end to end |
| Native Windows | Experimental: `.cmd` launchers and CI fixture tests only |

What has been verified, and how: [docs/LIVE_RESULTS.md](docs/LIVE_RESULTS.md).
The shortcut's supported shells, code audit, and remaining platform gaps are in [docs/PORTABILITY.md](docs/PORTABILITY.md).

## Permissions

- **Kiro** is launched with `--trust-all-tools` by default, so it runs commands and edits files without per-tool prompts. A worktree is not a sandbox. To restore per-tool approvals, redefine the whole `kiro` profile in the ignored `config/agents.local.json`:

  ```json
  {
    "agents": {
      "kiro": {
        "kind": "kiro",
        "args": ["chat", "--model", "claude-opus-5.5"],
        "start_timeout_ms": 60000
      }
    }
  }
  ```

  On the first trust-all launch kiro-cli asks for confirmation, and its default answer exits. Answer it in the worker's tab and relaunch if needed.
- **AGY** keeps its tool approvals. StudentCrew registers each exact crew worktree as a trusted AGY folder so startup doesn't stop on the folder-trust dialog ([details and opt-out](docs/AGY_TRUST.md)). The `agy-unattended` profile skips tool approvals and is used only with your explicit yes for a task.
- **Codex** keeps its own sandbox. If it is denied worktree or Herdr socket access, grant that through its permission controls.

Merges and destructive actions always wait for your approval. The coordinator pushes only if you have given it permission to.

## Known limits

- Native queued updates passed unattended wake-up and user-confirmed draft preservation in Herdr. Isolated server restart/recovery also passed; a complete interactive Herdr coordinator restart has not been exercised. The older explicitly configured `herdr` wake mode still types into the input.
- Worker idle status can include background work. The watcher waits for a fresh final report and allows a configurable 120-second grace period before flagging a missing report. A late report can recover without restarting the worker.
- StudentCrew cannot yet detect kiro-cli's trust-all confirmation screen; Herdr reports the agent as ready while it waits there.
- `bin/setup --install` has been exercised only with fake tools and installers, not on clean machines.

## Checks and troubleshooting

```sh
python3 -m pip install -e '.[dev]'
python3 -m pytest -q
```

From a plain Herdr shell, `./bin/live-check` sends AGY one small real prompt; `./bin/live-check --kiro` also checks Kiro and spends Kiro credits. `./bin/crew doctor` shows tool versions and config.

| Symptom | First check |
| --- | --- |
| Setup reports a tool as broken, incompatible or shadowed | Fix or update that copy with whatever installed it |
| Coordinator says it is outside Herdr | Start it with `./bin/coordinator` from a Herdr shell |
| `crew status` says the watcher targets another pane | If this chat is the coordinator now, run `./bin/crew rebind` |
| A Kiro worker exits right after launch | Accept the trust-all confirmation in its tab and relaunch |
| An AGY worker asks to trust a folder | Check `trust_agy_worktrees` in your config, then answer in that tab |
| A worker cannot start in its pane | Inspect the named tab and note the exact error |

More: [contributing](CONTRIBUTING.md), [security](SECURITY.md), [student access](docs/STUDENT_OFFERS.md).

## How it differs from firstmate

Firstmate is the broader orchestration project. StudentCrew deliberately focuses on a smaller preset workflow:

- **Focused workflow:** preset roles (Codex coordinates, Kiro handles demanding builds, AGY covers routine work and reviews) designed to make practical use of available tool allowances from one conversation.
- **One runtime:** Herdr owns terminals, agent state and messaging.
- **Small control surface:** plain routing rules, short briefs, local reports and an event-driven watcher.
- **Local delivery:** branches and approved merges, with no required PR or publishing pipeline.
- **Less machinery:** no fleet hierarchy or token telemetry; only narrow Kiro/AGY allowance checks.

It is an independent implementation and does not aim to replace firstmate. Models and profiles are configurable ([config/agents.json](config/agents.json)) and are not limited to student-only tiers; users supply their own accounts under vendor terms.

## Roadmap

- Broader native-app coverage beyond Calculator and the iOS counter-app check; physical-phone app flows through Device Hub still need a specific target app and test scenario.
- Detect kiro-cli's startup confirmation and add live runs on Linux, WSL 2 and native Windows.

## Credits

- **Kun Chen**: [firstmate](https://github.com/kunchenguid/firstmate) for the coordinator-and-crew design; [no-mistakes](https://github.com/kunchenguid/no-mistakes) for validation-workflow inspiration.
- **The Herdr team**: [Herdr](https://herdr.dev) and its [source](https://github.com/herdrdev/herdr), the runtime and messaging engine the crew runs on.
- **Peter Steinberger and Songkeys**: provider quota techniques from CodexBar and native Computer Use interoperability from claude-codex-computer-use; [source pins and MIT notices](third_party/README.md).
- **OpenAI, AWS (Kiro), Anthropic (Claude) and Google**: the coding tools and models used by the default crew. Those tools keep their own terms and licenses.

StudentCrew is written by Peleg Harnof; its original code is available under the [MIT license](LICENSE). Credits identify inspiration and dependencies, not endorsement.
