# Build status — October 17, 2026

StudentCrew v0.1 is a local foundation built on Herdr's native agent CLI. It has not passed a live multi-provider smoke test. The user's later feature benchmark has not started.

## Implemented

- Dependency-free Python runtime and `bin/crew` command; offline version/context doctor.
- Separate Git working copies from a selected baseline; existing staged, unstaged, and new user files stay intact.
- Native Herdr split, start, bind, atomic prompt/wait, and read adapters. Explicit IDs and background splits preserve focus.
- Worker roles, pinned Flash High launch, invocation limits, and prompt deadlines.
- Explicit native skill-loading instructions for every role and a guarded one-command conversation handoff. New Codex coordinators avoid the shared daemon.
- Short locks and state reloads so a waiting coordinator can delegate to a worker.
- Private request/response artifacts and an event log with local hash-chain checks.
- Tracked-change patches plus new-file contents/hashes, including staged and committed changes.
- Direct verification, full output, actual exit codes, deadlines, and process-group termination.
- Frozen checks, source-mutation/stale-evidence rejection, independent-review and coordinator-decision gates.
- Inspection-based recovery. It never blindly repeats a prompt or implies tests passed.
- Codex and AGY usage imports, separate token categories, provenance, and duplicate protection. Unknown usage is null.
- Human-intervention annotations with private notes and public category/count metadata.
- Matched benchmark preparation, an explicit parallel launcher, and guarded comparison.
- Allowlisted public metrics/milestone export. Exporting does not publish.

## Validation

Tests use real temporary Git repositories and check processes with synthetic Herdr/provider responses. They cover changed agent identity, blocked/working agents, uncertain submissions, nested delegation, changing source during checks/review, failed/missing checks, usage aggregation, log tampering, privacy sentinels, and concurrent benchmark submission.

Initial validation passed 50 automated tests and actual CLI fixture checks for preparation, correct failure/success exits, context refusal, and privacy export. The handoff update passed **57 automated tests**, plus the actual outside-context handoff refusal and offline doctor. Full output is preserved in private QA evidence. These tests establish harness behavior under fixtures, not account readiness or crew performance.

The first two full handoff suites exposed an immediate second-signal cleanup failure for orphaned children. Cleanup now allows a bounded child-exit grace period; persistent permission refusals become failed verification rather than an uncaught exception. The final full suite passed without changing sandbox or approval settings. Prior failures remain preserved; the exact operating-system cause of the transient signal error was not established.

## Pending live integration

This build chat is outside Herdr: `HERDR_ENV` is not `1`. The installed skill requires managed-pane context and says: “Do not inspect or control the focused Herdr session from outside Herdr.” The adapter stops before contacting a session in that situation.

Continue the live smoke test from Codex running in a Herdr pane. Check the actual student identities/models, native worker startup, blocked states, source/write restrictions, and provider telemetry. Native interactive Kiro is now primary; the design does not assume a separate headless API-key route is included in student benefits.

Kiro token parsing is intentionally unavailable until a native schema is observed and verified. Complete interactive-session accounting, quota snapshots, model-fallback detection, and per-invocation reconciliation remain live-integration work. The tool cannot yet report complete three-provider token totals.

AGY plan mode, sandbox flag, and normal permissions are requested. Those flags and source-change detection do not prove a preventive read-only security boundary. Write-refusal probes must succeed before unattended use. A worktree is not a security sandbox.

## Benchmark and publication

Wait for the user's feature, freeze the protocol, launch both arms in parallel, and grade both with identical independent checks. Preserve retries, human work, failures, missing usage, and shared-host/account contention.

No real feature race, performance claim, public repository, LinkedIn post, global installation, vendor permission change, or purchase has occurred.

The permanent folder still needs to be added as a saved local Codex project; the available app tools do not register new local folders.
