# Crew versus Codex comparison protocol

Status: tooling implemented; no user feature supplied and no real feature race run.

## Treatments

Does the Herdr-native crew produce acceptable implementations with less elapsed time, less manual work, or better allocation of existing subscriptions than a fresh Codex-only session?

Arm A uses a fresh Codex coordinator, Kiro builder, and Flash 3.8 High reviewer, plus discovery when useful. Arm B uses fresh Codex without delegated workers. Pin the same Codex model in both arms. Extra crew review is part of the treatment; apply an identical external acceptance grader to both arms.

## Freeze before execution

When the user supplies the feature, record the exact prompt, starting commit, acceptance criteria/checks, external grader, time/repair limits, dependency/network policy, and model/effort choices. Preserve task and harness hashes. Do not alter tests after observing which arm benefits.

Use independent working copies, fresh agent contexts, equivalent dependency state, and no cross-arm access to patches, conversations, or task-specific cached context. Observe model fallbacks; unresolved fallback invalidates a claim about the intended model combination.

```sh
./bin/crew benchmark prepare --repo /absolute/path/to/application --task /absolute/path/to/frozen-task.json --codex-model ACTUAL_CODEX_MODEL_ID
```

Preparation creates `PREPARED_NOT_STARTED`, not a model call. Start/bind fresh coordinators in their corresponding working copies and the crew's builder/reviewer before launch. Use actual returned pane IDs and unique agent names.

## Parallel execution and clocks

```sh
./bin/crew benchmark launch --pair /absolute/path/to/pair.json --instruction-file /absolute/path/to/common-instruction.txt --timeout-ms 600000
```

Both coordinator calls are scheduled concurrently. Capture actual starts and start skew; parallel is not mathematically simultaneous. Start the monotonic clock at each arm's first coordinator dispatch. Report setup separately.

The current acceptance endpoint is `crew finish` after the coordinator settles and source/check/review evidence is accepted. This includes delay before acceptance. Preserve dispatch-finished timestamps as a separate time-to-settled-candidate measure and disclose manual acceptance latency. Do not choose whichever endpoint favors the crew. Clock discontinuities invalidate elapsed-time comparison.

Parallel arms share hardware, storage, network, and potentially Codex account limits. Report that interference. A race is a case study; repeated, counterbalanced solo trials are needed for broader speed/efficiency claims. One feature does not establish a universal multiplier.

## Required records

- Frozen task/base/harness hashes; requested/observed models, efforts, CLI versions, permissions, and dependencies.
- UTC and monotonic clocks; setup, dispatch, candidate-ready and acceptance times; overlap and start skew.
- Harness operations, handoffs, visible responses, retries, timeouts, blocked states, source snapshots, check commands/output, and final artifacts.
- Native input/output/cache/reasoning/total tokens when observable. Preserve overlapping categories and cumulative/per-turn semantics; prevent double imports.
- All coordinator and worker work, including investigation, review, repair, and failures. Missing usage is unknown, not free. Never omit the crew's Codex overhead from a compute comparison.
- Provider credit/quota snapshots and reset windows where available; no invented token-to-credit or subscription-dollar conversion.
- Manual approvals, clarification, troubleshooting, and edits, with coverage audits.
- The same independent correctness/regression/maintainability rubric. A failing arm is a failure, not a timing win.

Native interactive telemetry remains a live-integration dependency. Kiro counters and complete interactive-session reconciliation are unverified at v0.1, so the tool refuses a complete token-efficiency claim. Terminal snapshots are not a complete internal tool trace.

## Reporting

```sh
./bin/crew benchmark compare --pair /absolute/path/to/pair.json
```

A ratio requires accepted/currently verified source and covered coordinator timing for both arms. This minimum gate does not replace auditing model parity, grading, deadlines, complete usage, and interference. Passing tests do not prove every requirement was covered.

Publish raw per-arm measurements, defined endpoints, missing data, failures/retries, and the rubric before conclusions. Distinguish useful subscription allocation from lower total compute consumption. Label one-feature results a case study.

For later GitHub/LinkedIn publication, use allowlisted exports. Review code rights/privacy, choose a license, and preserve sanitized evidence with the narrative. Raw prompts, private code, paths, credentials, account data, and unreviewed logs remain local. No automatic posting is included.
