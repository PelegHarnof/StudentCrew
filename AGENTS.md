# StudentCrew working rules

- Build on Herdr's native communication surface. Do not replace it with another messaging service or a file-based agent mailbox.
- Follow the installed Herdr agent skill. Live operations require inherited managed-pane context. Do not forge context or control another client's focused session from outside Herdr.
- Preserve one source writer per working copy. Coordinator waits must not hold locks needed by delegated workers.
- Preserve existing application edits. Prepare from a committed base without hidden stashes, resets, commits, or cleanup of user work.
- Freeze tasks and acceptance checks. Changed source requires fresh verification and review.
- Direct command results determine verification. Provider success and terminal lifecycle cannot override failed or missing checks.
- Google workers are pinned to `gemini-3.8-flash-high`; do not substitute Argon. Keep normal agent permissions and never add broad approval bypasses to make a test pass.
- Record execution, time, observed usage, uncertainty, and meaningful failures. Unavailable telemetry is unknown. Include coordinator overhead in comparisons.
- Keep raw prompts, traces, account data, paths, screenshots, databases, and private code Git-ignored. Public bundles use an allowlist.
- No feature benchmark until the user supplies its feature. Label synthetic fixtures; never turn fixture timings into performance claims.
- Publishing GitHub content or LinkedIn posts is a later user-directed action. Keep public drafts local.
