# StudentCrew

**A slimmer coding-agent crew for students, powered by Herdr.**

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-2E7D32)](LICENSE)

StudentCrew is a slimmer take on [Kun Chen's firstmate](https://github.com/kunchenguid/firstmate), whose single-coordinator, visible-crew workflow inspired it.

Talk to Codex. It hands work to Kiro and AGY, checks their reports and brings the results back to you. Each worker gets a visible Herdr terminal and its own Git worktree. A small Python watcher checks Herdr locally and wakes the coordinator only when something happens, so no model turns are spent on timed check-ins. StudentCrew has **no third-party runtime Python dependencies**; agent access, models and usage limits depend on your own accounts.

Status: live-tested on macOS with real agents, including complete build → review → approved-merge runs. Linux, WSL 2 and native Windows (experimental) have setup and launchers but no live agent run yet; draft-safe notifications remain unverified. See [validation results](docs/LIVE_RESULTS.md) and [setup](docs/SETUP.md).

## The crew

| Role | Agent | Work |
| --- | --- | --- |
| Coordinator | Codex | Plans, delegates, checks results and talks to you |
| Substantial builder | Kiro (Claude Opus 5.5) | Difficult implementation and second opinions |
| Staffer | AGY (Gemini 3.8 Flash High) | Small builds, research, reviews and testing |
| Runtime and messaging | [Herdr](https://herdr.dev) | Runs the terminals and delivers prompts and completion events |

Models and launch arguments live in [config/agents.json](config/agents.json); routing rules live in [config/routes.md](config/routes.md). When you ask the coordinator for "Claude", it uses Kiro with Claude Opus 5.5.

```mermaid
flowchart LR
    You --> Codex
    Codex --> Worker["Kiro or AGY · isolated worktree"]
    Worker --> Review["AGY review · build tasks"]
    Review --> Watcher["Python watcher"]
    Watcher --> Codex
```

Workers write a report when they finish; the report is the handoff. You review the outcome before anything is merged.

## Why StudentCrew?

It grew out of a student's setup: several useful AI tools, temporary student offers and limited credits worth stretching. "Student" reflects that budget; "Crew" reflects agents with complementary jobs. Codex coordinates because its usage is the scarcest; Kiro takes the hard builds; AGY takes routine builds, research, reviews and testing. The MIT-licensed code is free for anyone to use.

### The author's current setup

The author currently pays **$0 out of pocket for these subscriptions** through student and promotional benefits:

| Tool | The author's benefit | Official information |
| --- | --- | --- |
| ChatGPT Plus, including Codex | 4 free months | [ChatGPT for students](https://chatgpt.com/students/2026/) · [Codex in Plus](https://learn.chatgpt.com/docs/pricing) |
| Codex usage credits | $100 in ChatGPT credits for Codex | [Codex for Students](https://developers.openai.com/community/students) |
| Google AI Pro / Google One | Free for more than a year | [Google student offers](https://gemini.google/students/) |
| Kiro | Free for a year; 1,000 credits each month | [Kiro for Students](https://kiro.dev/students/) · [terms](https://kiro.dev/students/terms/) |

Terms as checked on October 21, 2026:

- **ChatGPT Plus:** for current students at eligible U.S. degree-granting institutions; claim by October 31, 2026. Codex is included under Plus usage limits, not as unlimited use. Plus renews at $20/month unless canceled.
- **Codex credits:** a separate offer for verified university students enrolled and residing in the U.S. or Canada. The $100 (2,500 credits) are ChatGPT credits that extend Codex beyond plan limits; they are not OpenAI API credits. One offer per student; credits expire 12 months after the grant.
- **Google:** the hub currently advertises one year free, which differs from the author's benefit. It does not set AGY CLI quotas; AGY access follows its own terms.
- **Kiro:** for students at participating universities; 1,000 credits monthly for 12 months, no rollover, then standard Free Tier limits.

Each offer has its own eligibility; claiming one does not include another. Check the links for current terms.

## Start

You need Python 3.11+, Git, Herdr, and signed-in `codex`, `kiro-cli` and `agy` CLIs. Get the checkout, then let setup check what is there:

```sh
git clone https://github.com/PelegHarnof/StudentCrew.git
cd StudentCrew
./bin/setup            # check only: no downloads or changes
./bin/setup --install  # show the plan, ask once, install only what is missing
```

On native Windows use `bin\setup.cmd`; on Windows, WSL 2 is the better-tested route. Setup reuses working tools whatever installed them, never upgrades or replaces them, and installs missing ones from the official vendor installers. It does not sign you in. Details, sources and the platform matrix: [docs/SETUP.md](docs/SETUP.md).

Sign in to each agent once (`codex`, `kiro-cli login`, `agy`), start `herdr`, and in a **shell pane inside Herdr** run:

```sh
./bin/coordinator
```

The launcher runs `codex --no-daemon` so Codex's commands inherit the Herdr pane environment (`bin\coordinator.cmd` on Windows). Run StudentCrew from this checkout; a standalone wheel installation is not a supported runtime setup.

Then describe the work in plain language, for example:

> Investigate the failing login flow in my app and report what needs fixing.

The coordinator picks a worker, writes its brief and ends its turn. A completion or approval event brings it back.

## Permissions

- **Kiro** launches with `--trust-all-tools`, by the owner's choice: it runs commands and edits files without asking per tool. A worktree is not a sandbox. To restore per-tool approvals, redefine the whole `kiro` profile in `config/agents.local.json` (a local profile replaces the shared one):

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
- **First trust-all launch:** kiro-cli shows a confirmation whose default answer exits. Answer it in the worker's tab. Crew cannot yet detect this screen, so the first launch may exit before starting work; relaunch after accepting. "Yes and do not ask again" stores a global kiro-cli setting that applies outside StudentCrew too.
- **AGY:** StudentCrew registers each exact Crew worktree in AGY's trusted folders so startup doesn't stop on the folder-trust dialog ([details and opt-out](docs/AGY_TRUST.md)). AGY tool approvals stay as configured. The `agy-unattended` profile skips them and is only used with your explicit yes for a task.
- **Codex** keeps its own sandbox. If it is denied worktree or Herdr socket access, grant that through its permission controls.

Sign-in and other CLI prompts can still need you. Merges and destructive actions always wait for your approval.

## Everyday commands

The coordinator normally runs these for you:

```sh
./bin/crew status
./bin/crew doctor
./bin/crew report <task-id>
./bin/crew send <task-id> "Follow-up instructions"
./bin/crew merge <task-id>
./bin/crew done <task-id>
./bin/crew rebind
```

Every build task is reviewed automatically by a fresh AGY session. Changes stay on a local `crew/<task-id>` branch until you approve the merge; workers never push or open PRs. Status, reports and notifications name each task's project and target branch. `crew merge` merges only into that recorded branch, and only when the project checkout is on it and has no uncommitted changes. `crew rebind` points the watcher at a restarted coordinator pane without losing queued notifications. After an approved merge and passing checks, the coordinator pushes the result by default, with no separate push approval. It never force-pushes or changes repository visibility.

Task state lives in the ignored `state/` and `.crew/` directories. Worktrees default to `~/.studentcrew/worktrees`. Personal overrides belong in the ignored `config/agents.local.json`; keep credentials out of repository files.

## How it differs from firstmate

Firstmate is the broader orchestration project. StudentCrew narrows the same workflow to one student and one setup:

- **One runtime:** Herdr owns the terminals, agent state and messaging.
- **Three clear roles:** Codex coordinates, Kiro handles hard builds, AGY covers inexpensive staff work and review.
- **Small control surface:** plain routing rules, short briefs, local reports and a Python watcher.
- **Local delivery:** branches and approved merges, with no required PR or publishing pipeline.
- **Less machinery:** no fleet hierarchy, quota engine, token telemetry, benchmark platform or default no-mistakes integration.

It is an independent implementation and does not aim to replace firstmate's broader feature set.

## Checks and troubleshooting

Install development tools and run the existing suite:

```sh
python3 -m pip install -e '.[dev]'
python3 -m pytest -q
```

From a plain Herdr shell, `./bin/live-check` checks AGY; `./bin/live-check --kiro` also checks Kiro and spends Kiro credits. It uses the configured profiles, so Kiro runs with all tools trusted. Answer any visible prompts yourself; blocked tabs stay open for inspection.

| Symptom | First check |
| --- | --- |
| Setup reports a tool as broken, incompatible or shadowed | Fix or update that copy with whatever installed it; setup never replaces it |
| Coordinator says it is outside Herdr | Start it with `./bin/coordinator` from a Herdr shell |
| `crew status` says the watcher targets another pane | If this is the coordinator now, run `./bin/crew rebind` |
| A Kiro worker exits right after launch | It likely declined the trust-all confirmation; accept it in that tab and relaunch |
| An AGY worker asks to trust a folder | Check `trust_agy_worktrees` in your config, then answer the prompt in that tab |
| Worktree or socket access is denied | Grant the access through the coordinator's permission controls |
| A new worker cannot start in its pane | Inspect the named tab; the earlier "pane not an available shell" failure has no confirmed root cause |
| A notification touches an unsent draft | Stop typing and keep the observation; draft-safe delivery, including `codex-queue`, is unverified |

More: [setup](docs/SETUP.md), [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), [AGY folder trust](docs/AGY_TRUST.md), [validation results](docs/LIVE_RESULTS.md) and the historical [handoff notes](docs/HANDOFF.md).

## Credits

- **Kun Chen**: [firstmate](https://github.com/kunchenguid/firstmate) for the coordinator-and-crew design; [no-mistakes](https://github.com/kunchenguid/no-mistakes) for validation-workflow inspiration.
- **The Herdr team**: [Herdr](https://herdr.dev) and its [source](https://github.com/herdrdev/herdr), the runtime and agent messaging engine that makes this crew possible.
- **OpenAI, AWS (Kiro), Anthropic (Claude) and Google**: the external coding tools and models used by the configured crew. Those tools keep their own terms and licenses.

StudentCrew's original code is available under the [MIT license](LICENSE). Credits identify inspiration and dependencies, not endorsement.
