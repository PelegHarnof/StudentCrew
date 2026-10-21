# Handoff: continue StudentCrew inside Herdr

**Status update, 2026-10-21:** environment, 13 tests, both agent file checks and dedicated completion wakes passed. Two real tasks (`agy-folder-trust`, `student-readme`) then completed build → automatic review → owner-approved merge → cleanup, and CI passed on the merge commit `df1befa`. Still open: draft-safe notification delivery, the root cause of an earlier "pane not an available shell" start failure, detecting kiro-cli's trust-all startup confirmation, a fresh `bin/live-check` rerun and clean-machine/Linux checks. By the owner's explicit decision, the `kiro` profile now runs with `--trust-all-tools`; AGY tool approvals and the Codex sandbox are unchanged. The repository remains private. Current results are in [LIVE_RESULTS.md](LIVE_RESULTS.md) and [RELEASE_READINESS.md](RELEASE_READINESS.md). The numbered plan below is the original handoff, kept as history. For current behavior and rules, README.md, AGENTS.md and docs/SETUP.md govern; where this file disagrees (for example on pushing or the test count), it is out of date.

Written 2026-10-21 by the Kiro session that planned and rebuilt this repo. Codex, read this once when the captain asks you to continue the setup, then follow "What's left". Nothing below has run live yet.

## What this project is

A slim, Herdr-only take on Kun Chen's firstmate for one person on student plans:

- **Codex (Plus)** coordinates and talks to the captain. It's the smartest model and the scarcest quota.
- **Kiro (Claude Opus 5.5, 1,000 credits/month)** does substantial implementation and second opinions.
- **AGY (Gemini 3.8 Flash High)** does simple builds, research, every review, and E2E/QA.

## Decisions (and why)

1. **Event-driven, not timer-driven.** Firstmate with a Codex primary wakes Codex every 180 seconds (`fm-watch-checkpoint.sh --seconds 180`) plus heartbeats while any task runs, and each wake re-reads a ~12k-token AGENTS.md and the whole conversation. Here, a free Python watcher (`crew watch`, its own Herdr tab) polls `herdr agent list` and sends Codex one `[crew]` message only when something happens. Codex sits idle at its prompt between events, so the captain can talk to it at any time.
2. **Build → review runs without Codex.** When a build worker finishes, the watcher spawns a fresh AGY reviewer on the same worktree, and wakes Codex once after the review. A fix round re-prompts the same reviewer.
3. **Codex reads reports, not panes.** Workers write `.crew/<id>.report.md`; `crew report` shows it with the review and diff stat. Codex reads the real diff when deciding. Firstmate does the same in spirit (sparse status lines, scout `report.md`).
4. **Routing is plain-English rules** in `config/routes.md`, read by Codex at dispatch (firstmate's dispatch-profile idea without its quota engine).
5. **Small edits: Codex does one-to-ten-line fixes itself**; everything else goes to a worker.
6. **No unit tests from workers unless asked; prove changes end-to-end** (Kun's stance: "AI-written unit tests and integration tests are empirically proven to be unhelpful").
7. **Delivery is a local branch** `crew/<id>`; the captain approves merges. No PRs or pushes by default.
8. **AGY keeps normal permissions.** `agy-unattended` (`--dangerously-skip-permissions`) is only for overnight E2E with the captain's explicit yes.
9. **Dropped from v0.1:** benchmark tooling, token telemetry, public export, hash-chained logs, dispatch caps, `resume-in-herdr`. Old code is preserved on branch `dev` (commit `de058e9`). The old AGY research reports are in `archive/` (git-ignored) and were found to contain errors; don't rely on them.
10. **Not using no-mistakes by default** (solo work, no PR flow). It can be added per project later.
11. **Computer use is parked.** Open ticket: Kiro has computer use only in Kiro Crew (`kiro-cli crew`, off by default); Claude Code has it but needs a Claude subscription; Codex's runtime is proprietary and its bridge spends Codex quota.

## What's left (in order)

Do these with the captain. Stop and report after any failure; don't work around it.

0. **Launch:** Codex must be started with `./bin/coordinator` (it runs `codex --no-daemon`). A plain `codex` attaches to the shared app-server daemon, which was started from Ghostty and runs commands without Herdr's `HERDR_ENV`/`HERDR_PANE_ID`, so the session-start check fails even inside Herdr. (Observed 2026-10-21: daemon pid started Oct 14 with `TERM_PROGRAM=ghostty` and no `HERDR_*` vars.)
1. **Sanity:** `./bin/crew doctor` and `python3 -m pytest -q` (13 tests should pass).
2. **Agents start under Herdr:** the captain runs `./bin/live-check` in a *plain shell* tab (not in Codex). It starts AGY with the crew's args in a throwaway repo, asks it to write a file, and records what Herdr reports to `state/live-check.json`. Then `./bin/live-check --kiro` (spends a few credits). Record which dialogs appeared (folder trust, sign-in, tool approval).
3. **Codex can run crew commands:** from Codex, run `./bin/crew status`. If `herdr` or `git worktree add` fails with a permission or socket error, Codex's sandbox is blocking it. Tell the captain; the options are relaunching Codex with `--add-dir ~/.studentcrew` or, if Herdr's socket is the problem, `--sandbox danger-full-access`. That's the captain's call.
4. **The wake works (the key test):** create a scratch repo (`git init /tmp/crew-wake && git -C /tmp/crew-wake commit --allow-empty -qm init`), then run
   `./bin/crew spawn wake-test --agent agy --kind scout --repo /tmp/crew-wake --task "List the files in this repo and report."`
   and **end your turn**. Within a few minutes a `[crew] wake-test ... finished` message should arrive as a new turn. Report whether it arrived, and how long it took.
5. **Typing collision:** repeat step 4, and have the captain type (but not send) text in Codex's input while the worker finishes. Report what happened. If the message merged with the draft, try `"wake": {"mode": "codex-queue", "codex_thread": "<this session id>"}` in `config/agents.local.json` and repeat.
6. **One real build:** a small real task with `--agent agy --kind build` on one of the captain's repos, through review, `crew report`, merge on the captain's yes, `crew done`.
7. **Record results** in a short `docs/LIVE_RESULTS.md` and fix anything that broke (tell the captain before large changes).

## Later

- Contribute to firstmate's Kiro adapter: test PR kunchenguid/firstmate#6808 (by Marsjohn-11) live on macOS + Herdr and post results there. Don't open a competing PR.
- Measure what an Opus 5.5 build costs in Kiro credits; adjust `config/routes.md`.
- Per-project "How to exercise this app" sections for E2E.
- Computer use for E2E (see decision 11).
- Public repo: license (MIT suggested), credits to Kun Chen (firstmate, no-mistakes), and Herdr.
