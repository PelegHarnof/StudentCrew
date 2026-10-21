# Development record

## October 17, 2026 — initial implementation

- Preserved the original proposal and revised plan locally. The user then specified Herdr communication and deferred the feature benchmark until after implementation.
- Inspected Herdr 0.9.3 metadata/schema and confirmed native agent kinds. This chat lacks managed-pane context; no live session or provider generation was started.
- Implemented isolation, evidence, direct verification, source gates, transport, usage imports, public projections, and matched/parallel benchmark tooling.
- The first test command selected Python without pytest. Reused an existing Python 3.13.3 environment; no package download was needed.
- First meaningful suite: **37 passed, 1 failed**. A coordinator wait held the run lock and blocked delegated work. Reworked locking and retained the regression test.
- Intermediate suite: **42 passed** after recovery/parallel fixtures and locking fixes. Final checks are captured in private QA evidence.
- A command-line smoke test found stale Python bytecode between rapid same-size edits. Per-check fresh cache locations now bypass old project bytecode, and a regression fixture verifies that an old passing module cannot hide changed failing source.
- Kept cache/reasoning token categories separate and avoided double-counting cumulative AGY usage. Kiro's native token schema remains unknown.
- Privacy-sentinel tests check that public projections exclude prompts, terminal text, arguments, and paths. No public repository or post was created.
- Final recorded validation: **50 tests passed**. Actual CLI fixtures also passed preparation, failing-check exit, corrected-check exit, outside-Herdr refusal, and public-projection checks. Startup argv capture and first-turn session metadata have regression coverage. These remain synthetic/development checks, not a feature race.

These are development/synthetic-fixture observations, not crew-versus-Codex performance results. Raw test outputs, local observations, and vendor snapshots remain Git-ignored.

## October 17, 2026 — communication instructions and conversation handoff

- Rechecked the assistant environment after the user reported opening Herdr. Neither inherited context variable was available, including from a non-login shell. No live session inspection, pane control, or provider generation was attempted.
- Confirmed that skills teach Herdr command usage; native agent commands deliver the prompts. Every dispatched role now explicitly loads the installed release-matched skill once when absent from context. Workers report in their own conversations; the coordinator routes work.
- Added `crew resume-in-herdr` to resume the existing conversation from an interactive managed shell, with its continuation prompt supplied automatically. The conversation UUID stays in private local configuration. The launcher records attempted and failed launches privately and does not claim live readiness.
- Installed Codex help confirms `--no-daemon`; the handoff and newly started coordinators use it. Shared-server environment inheritance remains a possible cause of missing context, not an established diagnosis.
- First two full suites each recorded **54 passed, 1 failed**: orphan-child cleanup raised a permission error on immediate SIGKILL after SIGTERM. An isolated rerun passed. Added a bounded grace period for children after the leader exits and explicit failed-check handling for persistent permission refusals. Retained both failures and added regression coverage without bypassing permissions.
- Final validation: **57 passed**; actual outside-context handoff refusal, offline doctor, and diff checks also passed. This is development evidence, not a live smoke test or performance measurement.
- No global skill installation, provider hook change, new conversation, account modification, feature benchmark, or publication was performed.
