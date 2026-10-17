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
