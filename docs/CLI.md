# CLI reference

Normally you speak to the launched coordinator and it uses these commands.
Run them from the source checkout as `./bin/crew …`, or as `crew …` after the
[optional shortcut](SHORTCUT.md). Native Windows uses `.\bin\crew.cmd …`.
`--help` on a command is the authority for its current options.

## Read local state

| Command | Result |
| --- | --- |
| `crew status` | Open tasks and watcher health; checks live agents when inside Herdr |
| `crew summary` | Recorded catch-up: attention items, reports, pending merge approval, running tasks and recent completions |
| `crew summary --hours 168 --limit 20` | A week of recent activity, with up to 20 tasks per section; all open tasks are eligible |
| `crew models` | Effective model and effort for each worker profile |
| `crew report <id>` | Worker report, review and available diff details; uses archived text after cleanup |
| `crew quota` | Kiro/AGY remaining allowances and resets, using the short-lived normalized cache |
| `crew quota --agent kiro --refresh --json` | Refresh one provider and print structured balances |
| `crew archives` | Text archive usage and its configured cap |
| `crew doctor` | Installed tool versions, configuration and watcher information |
| `crew computer doctor` | Native Mac controller/tool discovery; no model request or app action |

## Catch up

Type `$summary` in the coordinator, or ask “catch me up.” To use the slash
spelling in the Codex terminal, type a space before `/summary` so Codex
passes it to the coordinator as text. The `$summary` skill is included in the
StudentCrew checkout.

From a shell, `./bin/crew summary` reads recorded state directly without a model
call or consuming queued notices. Old reports deleted before preservation was
added cannot be reconstructed automatically.

## Change worker models

Run `crew models --agent kiro --effort high` or tell the coordinator to make the
change. For Antigravity, use the `agy` profile for regular workers and reviewers
and `agy-unattended` for explicitly authorized unattended tests.
[Model settings and examples](CONFIGURATION.md#model-and-effort).

## Work inside Herdr

```sh
./bin/crew spawn login-fix --agent kiro --kind build \
  --repo /absolute/path/to/app \
  --task 'Fix the login failure, verify it, and write your final report.'
./bin/crew send login-fix 'Also cover the expired-session case.'
./bin/crew report login-fix
```

Kinds available for direct dispatch are `build`, `scout` and `test`. Build review
is automatic by default. The worker gets its brief as soon as Herdr reports it
ready. `--task-file` accepts a written brief instead of
`--task`. `--base` selects the starting commit and `--target` records the branch
for an approved merge. Task IDs are permanent, including after cleanup.

For native app tests, add `--computer-app <bundle-id>` to an AGY `test` dispatch.
Repeat it for each authorized app. [Computer Use](COMPUTER_USE.md) explains
requirements, unattended permissions and example flows.

The coordinator can open a pull request for review or assign a build worker
to open it. The merge still requires the owner's explicit approval, whether
it goes through GitHub or the local command below.

```sh
./bin/crew merge login-fix
```

`merge` checks the recorded target and project cleanliness. When you're finished
with the task, optionally run `./bin/crew done login-fix`. It stops the workers,
saves their final briefs and reports, then removes the worktree. Branches with
commits are kept by default. Cleanup stops if uncommitted work, Git-ignored files outside `.crew`, or extra task evidence would be removed. [Preservation and cleanup](PRESERVATION.md).

The watcher starts on dispatch. Run `crew rebind` inside the coordinator that
should receive pending notices after a restart.
`crew watch` and `crew computer serve` are service commands used by the runtime;
they are not needed for normal conversation. See [notifications](NOTIFICATIONS.md).
