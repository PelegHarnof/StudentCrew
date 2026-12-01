# Routing rules

Read these before every `crew spawn`. Pick the best-fitting rule; if none fits, use the default. The captain can override any task by naming an agent. Kiro uses the signed-in account’s selected model in a local V3 session with Autonomous mode enabled by the owner.

| When the task is… | Use | Why |
| --- | --- | --- |
| A big or ambiguous multi-file feature, risky refactor, hard bug, or anything that needs holding many parts in mind | `--agent kiro --kind build` | Kiro is the configured builder for hard work; its usage is limited, so keep it for tasks like these |
| A simple implementation: small feature, mechanical edit, rename, copy change, config tweak | `--agent agy --kind build` | Well-specified work doesn't need the heavier builder |
| Research, codebase mapping, docs or API lookup, "how does X work" | `--agent agy --kind scout` | Read-only investigation; leaves a report, no code changes. Choose the number of workers to fit the task; no fixed scout count |
| Testing an existing change end-to-end, QA pass, reproducing a bug | `--agent agy --kind test` | Long, repetitive or resource-heavy work goes to the staff agent |
| Overnight or unattended E2E that would otherwise stop on every tool approval | `--agent agy-unattended --kind test` | Only with the captain's explicit yes for that task; skips AGY's permission prompts |
| A second opinion on a design or a risky diff (auth, payments, data loss, migrations), or AGY and Kiro disagree and you can't settle it by reading the code | `--agent kiro --kind scout`, with the branch or design to judge in the task (e.g. "review `git diff main..crew/x`") | A different model family from the reviewer |
| A one-line or few-line fix in one file that is already in your context | Do it yourself | Briefing a worker costs more than the fix |

Default: `--agent agy --kind build` for small work, `--agent kiro --kind build` when in doubt about difficulty.

Each build gets an automatic AGY review by default. If the builder revises the change, the existing reviewer can review it again.

Dispatch checks built-in Kiro/AGY allowances before creating a worktree. Use
`crew quota` for current balances; CodexBar is not required. A known exhausted
allowance blocks that profile. Unknown usage is not zero. Choose a fallback
explicitly and explain any switch; custom AGY models need an exact quota_group.

For native Mac app QA, add `--computer-app <bundle-id>` to an AGY `test` dispatch
(repeat for each app). Specify the build, initial state, exact flows, expected
results and evidence location in the task. Simulator uses
`com.apple.iphonesimulator` when installed; Xcode 27 Device Hub uses
`com.apple.dt.Devices` for both simulator and paired physical-phone interaction.
Run `crew computer doctor` once if capability
is uncertain. The app controller starts no Codex model; AGY supplies reasoning.
See docs/COMPUTER_USE.md. Keep unattended tests scoped to the owner's request.

When the owner returns, `crew summary` provides a local catch-up without model
calls or consuming notifications. Before cleanup, `crew done` saves small
briefs/reports within a fixed archive budget; move extra evidence to lasting
storage first. See docs/PRESERVATION.md.

Fallbacks:
- Kiro is out of usage or keeps failing → AGY.
- AGY fails the same task twice → Kiro, or do it yourself if it's small.
- Never fall back silently: tell the captain which agent you switched to and why.
