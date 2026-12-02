# Changelog

## 0.2.0

### Added

- Explicit coordinator activation through the launcher, with repository rules
  separated from optional workflow instructions.
- Separate authenticated Codex queue delivery for worker updates, preserving
  unfinished coordinator input and retaining failed deliveries for retry.
- Recorded-state catch-up summaries for open work, reports, decisions and recent
  completions, including report details retained after cleanup. Use `$summary`
  from the coordinator chat.
- Local worker model and effort selection for future launches through
  `crew models` or the coordinator.
- Built-in Kiro/AGY allowance readers adapted from CodexBar. Known exhaustion
  stops dispatch; unknown values remain visible. No CodexBar app is required.
- Immutable brief/report preservation before cleanup, capped at 128 MiB total
  and 256 KiB per file by default. Extra evidence requires preservation or an
  explicit discard; capacity failure leaves the worktree intact.
- Experimental app-scoped native Mac Computer Use for AGY test tasks through
  LCU. Includes fresh-state checks, budgets and release on idle or termination.
- Feature guides, source/license credits and repository release checks.
- A mission document explaining the student workflow and scope for contributors.

### Changed

- Kiro workers use CLI V3 with Claude Opus 5.5 at XHigh effort, one-session workspace trust, and the existing Trust All Tools behavior.
- The README leads with setup and links to Computer Use and permission details.
- Regular AGY workers and reviewers request Antigravity Auto mode, with
  Gemini 4 Hydrogen (High) as the packaged model.
- The coordinator can open a PR or assign it to a build worker. Merges still
  require owner approval.

### Fixed

- Protect Git-ignored local files during ordinary worktree cleanup.
- Preserve accepted notification delivery when a local event log write fails.
- Load scoped LCU tools for interactive Antigravity tests after a startup turn
  and register the exact MCP directory for workspace trust.
- Discover running Mac development builds and require a fresh app state after a locked-screen response.

- Premature missing-report notices when AGY is temporarily idle during background
  work; final reports now have a grace period and can recover late.
- Reuse of unchanged reports after follow-up prompts.
- New-pane startup races, with a bounded retry only for an explicit shell
  readiness refusal when no existing agent occupies that pane.
- Catch-up attention labels for failed or blocked test reports and reviews
  whose worker stopped or needs attention.
- Queue rebind requires the destination coordinator's own chat connection.
- Cleanup waits for workers and rechecks evidence before archiving their final
  reports and removing the worktree.
- Worker briefs and Computer Use settings use fresh paths so repository files
  and links cannot redirect or overwrite those writes.
- Report reads refuse linked paths that could point outside the worktree.
- Concurrent watcher starts share an exclusive lock to prevent duplicate delivery.
- AGY trust updates preserve symlinked settings. Catch-up flags builds whose
  automatic review failed to start.

See the [validation guide](docs/LIVE_RESULTS.md) for platform coverage.
