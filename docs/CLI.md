# CLI reference

Normally you speak to the launched coordinator and it uses these commands.
Run them from the source checkout as `./bin/crew …`, or as `crew …` after the
[optional shortcut](SHORTCUT.md). Native Windows uses `bin\crew.cmd …`.
`--help` on a command is the authority for its current options.

## Read local state

| Command | Result |
| --- | --- |
| `crew status` | Open tasks and watcher health; checks live agents when inside Herdr |
| `crew summary` | Recorded catch-up: attention items, reports, pending merge approval, running tasks and recent completions |
| `crew summary --hours 168 --limit 20` | A week of recent activity, with up to 20 tasks per section; all open tasks are eligible |
| `crew report <id>` | Worker report, review and available diff details; uses archived text after cleanup |
| `crew quota` | Kiro/AGY remaining allowances and resets, using the short-lived normalized cache |
| `crew quota --agent kiro --refresh --json` | Refresh one provider and print structured balances |
| `crew archives` | Text archive usage and its configured cap |
| `crew doctor` | Installed tool versions, configuration and watcher information |
| `crew computer doctor` | Native Mac controller/tool discovery; no model request or app action |

`summary` reads recorded state without model calls or consuming queued notices.
It is a shell command, not a registered `/summary` slash command. Ask the
coordinator “catch me up” to use it conversationally. Old reports deleted before
preservation was added cannot be reconstructed automatically.

## Work inside Herdr

```sh
./bin/crew spawn login-fix --agent kiro --kind build \
  --repo /absolute/path/to/app \
  --task 'Fix the login failure, verify it, and write your final report.'
./bin/crew send login-fix 'Also cover the expired-session case.'
./bin/crew report login-fix
```

Kinds available for direct dispatch are `build`, `scout` and `test`. Build review
is automatic by default. `--task-file` accepts a written brief instead of
`--task`. `--base` selects the starting commit and `--target` records the branch
for an approved merge. Task IDs are permanent, including after cleanup.

For native app tests, add `--computer-app <bundle-id>` to an AGY `test` dispatch.
Repeat it for each authorized app. [Computer Use](COMPUTER_USE.md) explains
requirements, unattended permissions and example flows.

Only after the owner approves:

```sh
./bin/crew merge login-fix
./bin/crew done login-fix
```

`merge` checks the recorded target and project cleanliness. `done` preserves small
briefs/reports before closing tabs and removing the worktree; nonempty branches
are kept by default. Extra evidence blocks normal cleanup. `--force` explicitly
discards uncommitted work and extra evidence; it does not bypass the archive cap.
See [preservation](PRESERVATION.md) before using it.

The watcher starts on dispatch. `crew rebind` deliberately points it at the
current launched coordinator after a restart, preserving pending notices.
`crew watch` and `crew computer serve` are service commands used by the runtime;
they are not needed for normal conversation. See [notifications](NOTIFICATIONS.md).
