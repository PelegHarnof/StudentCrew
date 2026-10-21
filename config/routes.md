# Routing rules

Read these before every `crew spawn`. Pick the best-fitting rule; if none fits, use the default. The captain can override any task by naming an agent. "Claude" means `--agent kiro` (Claude Opus 5.5, all tools trusted), not a standalone Claude Code session.

| When the task is… | Use | Why |
| --- | --- | --- |
| A big or ambiguous multi-file feature, risky refactor, hard bug, or anything that needs holding many parts in mind | `--agent kiro --kind build` | Claude Opus 5.5 is the strongest builder; Kiro credits are limited, so spend them here |
| A simple implementation: small feature, mechanical edit, rename, copy change, config tweak | `--agent agy --kind build` | Flash High is cheap and good enough for well-specified work |
| Research, codebase mapping, docs or API lookup, "how does X work" | `--agent agy --kind scout` | Read-only investigation; leaves a report, no code changes |
| Testing an existing change end-to-end, QA pass, reproducing a bug | `--agent agy --kind test` | Long, tedious, resource-heavy work belongs on the free tier |
| Overnight or unattended E2E that would otherwise stop on every tool approval | `--agent agy-unattended --kind test` | Only with the captain's explicit yes for that task; skips AGY's permission prompts |
| A second opinion on a design or a risky diff (auth, payments, data loss, migrations), or AGY and Kiro disagree and you can't settle it by reading the code | `--agent kiro --kind scout`, with the branch or design to judge in the task (e.g. "review `git diff main..crew/x`") | A different, stronger model family |
| A one-line or few-line fix in one file that is already in your context | Do it yourself | Briefing a worker costs more than the fix |

Default: `--agent agy --kind build` for small work, `--agent kiro --kind build` when in doubt about difficulty.

Every `build` is reviewed automatically by AGY in a fresh session (pass `--no-review` only for trivial changes).

Fallbacks:
- Kiro is out of credits or keeps failing → AGY.
- AGY fails the same task twice → Kiro, or do it yourself if it's small.
- Never fall back silently: tell the captain which agent you switched to and why.
