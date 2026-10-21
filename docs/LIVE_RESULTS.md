# Live validation results

Updated 2026-10-21. Development preview; results below distinguish execution from inspection. Raw reports and timing remain in the local, Git-ignored `state/evidence/` directory.

| Check | Result | Evidence or limit |
| --- | --- | --- |
| Herdr environment and `crew doctor` | Passed | macOS, Herdr 0.9.5; configured CLIs found |
| Existing pytest suite | Passed | 13 tests; re-run after the live-check edit |
| AGY live file check | Passed | Exact `OK` file and `DONE`, after owner folder trust |
| Kiro live file check | Passed | Exact `OK` file and `DONE`, after write and verification approvals |
| Coordinator crew commands | Passed with approved access | Default sandbox denied worktree/socket access; approved execution launched the worker |
| Dedicated completion wake | Passed | A scratch-repo scout finished and its notification reached this conversation |
| Draft/typing collision check | Unresolved | Second scout finished; completion text appeared attached to an owner request. Draft preservation was not confirmed |
| Full real build → review → integration | Incomplete | The polish builder failed to start: target pane was not an available shell. Documentation preparation continued directly |
| Permanent full-permission defaults | Not applied | Automatic approval review required explicit confirmation of permanent changes across all three agents |

## Fixes made

`bin/live-check` now uses UUID-suffixed agent names, stores scratch repositories under ignored `state/`, and preserves blocked approval tabs, including unresolved startup dialogs. Syntax and existing tests passed afterward. A fresh live run of the modified script remains pending; the individual agent checks above are separate results.

## Wake timing

The first dedicated scout wrote its report **22.0 seconds after prompting**. Its completion turn was processed **271.2 seconds after dispatch**, including time while the coordinator handled another request. This is not an isolated notification-latency benchmark.

## Private-repository preparation

The documented editable installation passed in a fresh project-local environment, the installed CLI reported `0.2.0`, and the 13 existing tests passed in 7.97 seconds. Python/shell syntax, README-relative links and launcher argument/environment smoke checks passed. A local wheel built with its MIT license included; source-checkout runtime remains the supported setup. A credential-pattern/artifact scan found no matches in 25 current files and 42 existing-history blobs, and the local-only ignore checks passed. This pattern scan is not a substitute for a complete pre-publication privacy review. Evidence is under local `state/evidence/release-prep/`.

## Remaining live checks

1. Repair and retest worker startup when a freshly created pane is not yet an available shell.
2. Exercise a real build, automatic review, integration and cleanup from start to finish.
3. Verify a draft-safe notification transport and repeat the unsent-draft test with the owner present.
4. Rerun the modified live-check script end to end; verify repeat runs and blocked-tab handling.
5. Verify any requested permission-default changes only after their exact scope is confirmed.

See [release readiness](RELEASE_READINESS.md) before changing repository visibility.
