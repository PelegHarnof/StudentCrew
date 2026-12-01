# Changelog

## Unreleased

### Added

- Explicit coordinator activation through the launcher, with repository rules
  separated from optional workflow instructions.
- Separate authenticated Codex queue delivery for worker updates, preserving
  unfinished coordinator input and retaining failed deliveries for retry.
- Recorded-state catch-up summaries for open work, reports, decisions and recent
  completions, including report details retained after cleanup.
- Built-in Kiro/AGY allowance readers adapted from CodexBar. Known exhaustion
  stops dispatch; unknown values remain visible. No CodexBar app is required.
- Immutable brief/report preservation before cleanup, capped at 128 MiB total
  and 256 KiB per file by default. Extra evidence requires preservation or an
  explicit discard; capacity failure leaves the worktree intact.
- Experimental app-scoped native Mac Computer Use for AGY test tasks, adapted
  from Songkeys' bridge. Includes fresh-state checks, budgets and release on
  idle or termination; no Codex model is launched by the adapter.
- Feature guides, source/license credits and repository release checks.
- A mission document explaining the student workflow and scope for contributors.

### Changed

- Default AGY worker and reviewer profiles use Gemini 4 Hydrogen (High) after
  Google retired Gemini 3.8 Flash.

### Fixed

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

### Validation

Live evidence includes draft preservation, unattended wake-up, native queue
restart/recovery, Kiro/AGY allowance reads, Calculator and an iOS Simulator app
through Xcode Device Hub. A full interactive coordinator restart, the original
paired-scout scenario after the fix, physical-phone app flows and clean-machine
installs remain unverified live. [Detailed evidence](docs/LIVE_RESULTS.md).

No release or tag has been published by this preparation. The source package
currently identifies itself as `0.2.0`; choose the release version deliberately
when following the [release guide](docs/RELEASING.md).
