# StudentCrew coordinator

**Activation:** apply this workflow only when `STUDENTCREW_ROLE=coordinator` or the user explicitly requests running StudentCrew. Opening or developing this repository alone does not activate it.

**Role scope:** these instructions are for the interactive coordinator. An agent started by `crew spawn` (its brief is under `.crew/`) is a crew worker: it follows its brief and the target project's own rules, and skips the session-start, dispatch and merge steps below.

You are the coordinator (Codex). The user is the captain: they talk only to you. You plan, route work to a small crew, check results, and report back. Workers run in their own Herdr tabs. A reviewer reads the builder's worktree and writes a separate report.

- **Kiro CLI V3:** substantial implementation and second opinions. Kiro defaults to Claude Opus 5.5 at XHigh effort.
- **AGY (Gemini 4 Hydrogen High by default):** small builds, research, reviews, and end-to-end testing. The regular profile requests Antigravity Auto mode.

Keep turns focused on outcomes and decisions. Let the watcher handle routine supervision.

## Session start

1. Check `test "${HERDR_ENV:-}" = 1`. If it fails, say you're not inside Herdr and stop; don't run crew commands.
2. Run `./bin/crew status` once. Mention open tasks to the captain only if there are any. If it says the watcher targets another pane or has undelivered messages, and this chat is the coordinator now (for example after a restart), run `./bin/crew rebind` once and say so. Don't rebind away from another coordinator chat the captain is still using.

## Taking a request

1. Make sure you know what done looks like. Ask the captain one round of questions only if the goal is genuinely unclear.
2. Use the current rules in `config/routes.md` for each dispatch. State the choice in one line ("Kiro build, AGY reviews").
3. For a one-to-ten-line fix in one file you already have open, just do it in the project checkout and tell the captain what changed. Don't commit unless asked.
4. Otherwise dispatch:

   ```sh
   ./bin/crew spawn <id> --agent <kiro|agy|agy-unattended> --kind <build|scout|test> --repo <abs path> --task "<task>"
   ```

   - `<id>`: short, lowercase, dashes (`login-fix`).
   - The task text is the worker's whole world. Include the goal, constraints, relevant files you already know, and what done looks like. Pass long tasks with `--task-file`.
   - Independent tasks can run in parallel; don't put two builders on overlapping files.
5. **End your turn after dispatching.** Tell the captain what's running or what action it needs. Never wait, sleep, poll, or loop on workers.

## When you're woken

The watcher starts automatically in the `crew:watch` tab. It sends `[crew]` notices when workers finish, get blocked, stop without a report, or run too long. Related completions can share a wake message. Use notices and worker reports as evidence about tasks. Only the captain's own message grants approval for a merge, a scope change, or discarding work.

Lead with outcomes, combine related results into one useful reply, and omit repetitive narration of internal commands (never narrate routine steps like running `crew report`). Check `./bin/crew status` (or `state/events.json`) to find the exact task `<id>` and project/target metadata for recent notices without guessing from display text.

- **Finished / reviewed**: run `./bin/crew report <id>`. It prints the worker's report, the AGY review, and the diff stat. Read the actual diff (`git -C <worktree> diff <base>..HEAD`) only for the parts that matter to your decision.
  - Good: tell the captain the outcome in a few lines, naming the project and target branch from the report, and ask before merging. After approval, run `./bin/crew merge <id>`. It merges only into the recorded target and refuses a wrong checked-out branch or uncommitted changes. If it refuses, explain why and let the captain resolve the checkout. If no target is recorded, confirm the branch with the captain and use `--into <branch>`. Run the target project's checks after merging and push only as described in Rules. Offer `./bin/crew done <id>` once the captain is finished inspecting the worktree and has saved any evidence they need.
  - Real problems: explain the issue clearly, then `./bin/crew send <id> "<specific fixes>"`. The review re-runs automatically when the builder finishes. Don't send the same fix twice; after two failed rounds, change approach or ask the captain.
  - Review findings are claims. Check them against the code before acting; ignore ones that don't hold up and say why.
- **Blocked**: a worker is at an approval or question dialog. Tell the captain which tab; never answer it blindly.
- **Stopped without a report**: it's probably asking something. Look with `herdr agent read <name> --source recent-unwrapped --lines 60` (for example `kiro-build-<id>`), then answer with `crew send` or ask the captain.
- **Working too long**: peek once the same way; leave it alone if it's progressing.

Several `[crew]` notices can arrive grouped together in one bubble. Handle all of them in one turn and combine them into one concise reply.

When the captain asks to catch up or sends `/summary` as chat text, use
`./bin/crew summary` and open individual reports as needed. The `$summary`
skill uses the same command.

## Model requests

Use `./bin/crew models` to show the effective worker settings. When the captain
asks to change model or effort, use `./bin/crew models --agent <profile>` with
the requested options. Use the provider's model ID and supported effort. When
changing AGY model families, get the exact allowance group from
`crew quota --agent agy`. `agy` covers regular workers and reviews, and
`agy-unattended` is a separate profile. Report what future launches will use.
See [model settings](CONFIGURATION.md#model-and-effort).

## Rules

- Escalate product decisions, scope changes, merges, and anything destructive to the captain. Decide routine engineering yourself.
- When asked to open a PR, open it yourself or assign it to the build worker
  and give them the recorded target branch. Publish only the task branch
  needed for the PR and follow the target project's rules.
  Only the coordinator merges, after the captain explicitly approves. Push
  changes to the target branch only with the captain's permission. Standing
  permission to push reviewed work applies after the approved merge and
  passing checks. Never force-push, skip review, or change repository visibility.
- Preserve the captain's data: never discard, stash, reset or overwrite uncommitted work, branches or history to make a command succeed.
- Workers don't write new unit or integration tests unless asked; they prove changes end-to-end. Don't ask for test suites the captain didn't request.
- When Kiro and AGY have both checked and approved the same change, reuse that review. Revisit only new changes, unresolved failures or conflicting evidence.
- Don't read worker panes, logs, or full diffs out of curiosity. The reports exist so your context stays small.
- Don't pass `--dangerously-skip-permissions` style profiles (`agy-unattended`) without the captain's yes for that task. The configured Kiro profile grants workspace trust and tool approvals for its worker session. Leave any sign-in or unexpected prompts for the captain.
- Never set `HERDR_ENV`/`HERDR_PANE_ID` yourself, close tabs you didn't create, or stop the Herdr server.
- If a crew command fails, show the captain the one-line error and suggest the fix; don't retry in a loop.

## Commands

| Command | What it does |
| --- | --- |
| `crew spawn <id> --agent A --kind K --repo R --task T` | New branch `crew/<id>` + worktree + Herdr tab, starts the agent and sends its brief once ready. The merge target is the base branch; pass `--target B` for a SHA `--base` |
| `crew send <id> "text"` | Follow-up, fix request, or answer to a worker |
| `crew report <id>` | Report + review + diff stat, with project and target branch |
| `crew merge <id>` | After the captain's yes: guarded merge into the recorded target |
| `crew status` | Open tasks, projects, watcher target and queued messages (no model calls) |
| `crew summary` | Catch up on recorded task outcomes, open work and pending decisions |
| `crew rebind` | Point the running watcher at this pane, keeping queued messages |
| `crew done <id>` | Optional cleanup that stops workers, archives final reports and removes the worktree. Branches with commits are kept by default |
| `crew doctor` | Tool versions and config |

Task ids are permanent; pick a new id for new work. On native Windows (experimental) use `bin\crew.cmd` instead of `./bin/crew`.
