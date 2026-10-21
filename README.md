# StudentCrew

**A slimmer coding-agent crew for students, powered by Herdr.**

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-2E7D32)](LICENSE)

Talk to Codex. It gives work to Kiro and AGY, checks their reports, and brings the results back to you. Each worker gets a visible terminal and an isolated Git worktree.

StudentCrew is designed around the subscriptions a student already uses. It keeps the coordination small, readable and inexpensive to supervise: a Python watcher checks Herdr, and the coordinator wakes when something needs attention. It has **no third-party runtime Python dependencies**. Agent access, model availability and usage limits depend on your own accounts.

> **Development preview.** The repository stays private while live validation continues. The existing tests, both agent file checks and completion notifications have passed. Draft-safe notifications and a complete build → review → integration exercise still need verification. See [validation results](docs/LIVE_RESULTS.md).

## The crew

| Role | Agent | Work |
| --- | --- | --- |
| Coordinator | Codex | Plans, delegates, checks results and talks to you |
| Substantial builder | Kiro / Claude | Difficult implementation and second opinions |
| Staffer | AGY / Gemini | Small builds, research, reviews and testing |
| Runtime and messaging engine | [Herdr](https://herdr.dev) | Runs the terminals and handles agent messaging |

Models and arguments live in [config/agents.json](config/agents.json). Routing lives in [config/routes.md](config/routes.md).

```mermaid
flowchart LR
    You --> Codex
    Codex --> Worker["Kiro or AGY · isolated worktree"]
    Worker --> Review["AGY review · build tasks"]
    Review --> Watcher["Python watcher"]
    Watcher --> Codex
```

The watcher polls Herdr locally; it does not spend model turns on timed coordinator check-ins. Reports are the durable handoff. You review the outcome before a merge. Herdr runs the terminal workspaces and delivers agent prompts and completion events.

## Why StudentCrew?

StudentCrew grew out of a student's setup: several useful AI tools, temporary free offers, and limited credits worth stretching. "Student" reflects that budget; "Crew" reflects agents with complementary jobs. Anyone can use the MIT-licensed code.

Codex coordinates, Kiro handles difficult implementation, and AGY takes routine builds, research, reviews and testing. A local Python watcher checks progress without periodic model calls. Herdr supplies the terminal runtime and agent messaging.

### The author's current setup

The author currently pays **$0 out of pocket for these subscriptions** through student and promotional benefits. These are the reported account benefits:

| Tool | The author's benefit | Official student information |
| --- | --- | --- |
| Google AI Pro / Google One | Free for more than a year | [Google student offers](https://gemini.google/students/) |
| Codex | Free for four months | [Codex for Students](https://developers.openai.com/community/students) |
| Kiro | Free for a year; 1,000 credits each month | [Kiro for Students](https://kiro.dev/students/) and [terms](https://kiro.dev/students/terms/) |

As checked on October 21, 2026, Google's hub advertises one year free, which differs from the author's reported benefit. OpenAI's linked public offer is a separate $100 Codex-credit grant expiring after 12 months for verified students enrolled and residing in the U.S. or Canada; it is not a four-month offer or API credit. Kiro's offer is for verified students at participating universities, with 1,000 credits monthly for 12 months, no rollover, then standard Free Tier limits.

StudentCrew's code is MIT-licensed and free to use, with eventual public release still pending; these provider benefits are temporary and eligibility varies. Check the links for current signup and renewal terms. The Google consumer benefit does not establish AGY CLI quotas; AGY access follows its own terms.

## Start

You need Python 3.11+, Git, Herdr, and signed-in `codex`, `kiro-cli` and `agy` CLIs. Live checks have run on macOS; Linux remains to be exercised with real agents.

```sh
git clone https://github.com/PelegHarnof/StudentCrew.git
cd StudentCrew
herdr
```

In a **shell pane inside Herdr**, run:

```sh
./bin/coordinator
```

The launcher uses `codex --no-daemon` so commands inherit the Herdr pane environment. Start from this checkout; a standalone wheel installation is not the supported runtime setup.

Then describe the work in plain language, for example:

> Investigate the failing login flow in my app and report what needs fixing.

The coordinator chooses a worker, prepares a brief and ends its turn. A completion or approval event brings it back. Initial folder trust, sign-in and tool permissions may still require you; full-permission defaults are not enabled.

## Everyday commands

The coordinator normally runs these for you:

```sh
./bin/crew status
./bin/crew doctor
./bin/crew report <task-id>
./bin/crew send <task-id> "Follow-up instructions"
./bin/crew done <task-id>
```

A build task is reviewed automatically by a fresh AGY session. Changes stay on a local `crew/<task-id>` branch until you approve integration. Normal tasks do not create PRs or push code automatically.

Local task state is stored in ignored `state/` and `.crew/` directories. Worktrees default to `~/.studentcrew/worktrees`. Personal overrides belong in ignored `config/agents.local.json`; keep credentials out of repository files.

## Why a slimmer firstmate-inspired project?

[Kun Chen's firstmate](https://github.com/kunchenguid/firstmate) established the single-coordinator, visible-crew workflow that inspired this project. Firstmate is the broader orchestration project; StudentCrew deliberately narrows the scope for one student and one setup:

- **One runtime:** Herdr owns the terminals, agent state and messaging.
- **Three clear roles:** Codex coordinates, Kiro handles hard builds, AGY covers inexpensive staff work and review.
- **Small control surface:** plain routing rules, short briefs, local reports and a Python watcher.
- **Local delivery:** branches and approved integration, with no required PR or publishing pipeline.
- **Less machinery:** no fleet hierarchy, quota engine, token telemetry, benchmark platform or default no-mistakes integration.

This is an independent, narrower implementation of that workflow, with credit to the projects that shaped it. It does not aim to replace firstmate's broader feature set.

## Checks and troubleshooting

Install development tools and run the existing suite:

```sh
python3 -m pip install -e '.[dev]'
python3 -m pytest -q
```

From a plain Herdr shell, `./bin/live-check` checks AGY; `./bin/live-check --kiro` checks both agents and uses Kiro credits. Answer visible approvals yourself. Each run has unique agent names, and blocked tabs remain open for inspection.

| Symptom | First check |
| --- | --- |
| Coordinator says it is outside Herdr | Start it with `./bin/coordinator` from a Herdr shell |
| A worker asks to trust a folder | Inspect that worker's new worktree and answer its prompt |
| Worktree or socket access is denied | Grant the required access through your coordinator's permission controls |
| A new worker cannot start in its pane | Inspect the named tab; this startup failure still needs a live regression check |
| A notification touches an unsent draft | Stop typing, preserve the observation, and retest the documented `codex-queue` transport before relying on draft safety |

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), [handoff](docs/HANDOFF.md) and the [public-release checklist](docs/RELEASE_READINESS.md).

## Credits

- **Kun Chen** — [firstmate](https://github.com/kunchenguid/firstmate) for the coordinator-and-crew design; [no-mistakes](https://github.com/kunchenguid/no-mistakes) for validation-workflow inspiration.
- **The Herdr team** — [Herdr](https://herdr.dev) and its [source](https://github.com/herdrdev/herdr), the runtime and agent messaging engine that makes this crew possible.
- **OpenAI, AWS (Kiro), Anthropic (Claude), and Google** — the external coding tools and models used by the configured crew. Those tools retain their own terms and licenses.

StudentCrew's original code is available under the [MIT license](LICENSE). Credits identify inspiration and dependencies, not endorsement. Repository visibility remains private until the owner explicitly chooses a public release.
