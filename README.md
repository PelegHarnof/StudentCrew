# StudentCrew

**A focused coding-agent crew for students, powered by Herdr.**

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-2E7D32)](LICENSE)

StudentCrew is inspired by [Kun Chen's firstmate](https://github.com/kunchenguid/firstmate), whose single-coordinator, visible-crew workflow pioneered this approach. It runs on [Herdr](https://herdr.dev).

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

The coordinator picks a worker, dispatches it and ends its turn; you can keep talking to it meanwhile. When the work is done it summarizes the result and asks before merging. You don't need to run crew commands yourself; the coordinator uses them as described in [AGENTS.md](AGENTS.md). Run StudentCrew from this checkout; a standalone wheel install is not supported.

## Platforms

| Environment | Status |
| --- | --- |
| macOS | Full workflow tested with real agents (Apple Silicon) |
| Linux | Setup and launchers; CI fixture tests only, no live agent run yet |
| Windows via WSL 2 | Recommended Windows route; not yet run end to end |
| Native Windows | Experimental: `.cmd` launchers and CI fixture tests only |

What has been verified, and how: [docs/LIVE_RESULTS.md](docs/LIVE_RESULTS.md).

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

- Notifications are typed into the coordinator's input. Whether an unsent draft there is preserved is not yet verified, including for the `codex-queue` wake mode.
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
- **Less machinery:** no fleet hierarchy, quota engine or token telemetry.

It is an independent implementation and does not aim to replace firstmate. Models and profiles are configurable ([config/agents.json](config/agents.json)) and are not limited to student-only tiers; users supply their own accounts under vendor terms.

## Roadmap

- **Computer-use end-to-end checks (research).** Explore browser and desktop E2E checks run by workers, plus a supported Codex Computer Use integration where feasible. Minimize coordinator turns and make model usage costs explicit: Codex still handles dispatch and review, and worker models use their own limits. Nothing here is implemented yet.
- Close the known limits above: draft-safe notifications, detecting kiro-cli's startup confirmation, and live runs on Linux, WSL 2 and native Windows.

## Credits

- **Kun Chen**: [firstmate](https://github.com/kunchenguid/firstmate) for the coordinator-and-crew design; [no-mistakes](https://github.com/kunchenguid/no-mistakes) for validation-workflow inspiration.
- **The Herdr team**: [Herdr](https://herdr.dev) and its [source](https://github.com/herdrdev/herdr), the runtime and messaging engine the crew runs on.
- **OpenAI, AWS (Kiro), Anthropic (Claude) and Google**: the coding tools and models used by the default crew. Those tools keep their own terms and licenses.

StudentCrew is written by Peleg Harnof; its original code is available under the [MIT license](LICENSE). Credits identify inspiration and dependencies, not endorsement.
