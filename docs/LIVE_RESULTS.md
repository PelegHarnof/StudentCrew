# Live validation results

Updated 2026-10-21. Results below distinguish execution from inspection. Raw reports and timing remain in the local, Git-ignored `state/evidence/` directory.

| Check | Result | Evidence or limit |
| --- | --- | --- |
| Herdr environment and `crew doctor` | Passed | macOS, Herdr 0.9.5; configured CLIs found |
| Existing pytest suite | Passed | 13 tests in all six CI jobs (Ubuntu, macOS, Windows × Python 3.11, 3.13) at code commit `45791a5`; earlier 3.52 s locally at merge commit `df1befa` |
| Latest CI | Passed | [Run 39679191824](https://github.com/PelegHarnof/StudentCrew/actions/runs/39679191824) on `45791a5`, 6/6 jobs. Fixture scope only: tests with a fake Herdr, shell/PowerShell syntax, launcher and process-liveness checks and a setup check-only run; no real installers or live agents |
| AGY live file check | Passed | Exact `OK` file and `DONE`, after owner folder trust (before automatic worktree trust) |
| Kiro live file check | Passed | Exact `OK` file and `DONE`, after write and verification approvals. This used the earlier profile without `--trust-all-tools` |
| Coordinator crew commands | Passed with approved access | Default sandbox denied worktree/socket access; approved execution launched the worker |
| Dedicated completion wake | Passed | A scratch-repo scout finished and its notification reached this conversation |
| Draft/typing collision check | Unresolved | Second scout finished; completion text appeared attached to an owner request. Draft preservation was not confirmed |
| Full real build → review → integration | Passed | Tasks `agy-folder-trust` and `student-readme` each completed build → automatic independent review → owner-approved merge → cleanup; combined at `df1befa` |
| Automatic AGY worktree trust | Passed | Live probe reached ready in 3.98 s with no folder-trust dialog; 11 fixture checks passed; AGY `toolPermission` unchanged |
| Kiro `--trust-all-tools` default | Applied by owner decision | First launch of task `claude-docs` stopped at kiro-cli's trust-all confirmation (default answer exits) and did no work; Herdr reported the agent ready at that screen. Relaunched in the same pane after the confirmation was accepted with "Yes and do not ask again" |
| Other permission defaults | Not changed | AGY tool approvals and Codex sandbox stay as configured |

## Fixes made

`bin/live-check` now uses UUID-suffixed agent names, stores scratch repositories under ignored `state/`, and preserves blocked approval tabs, including unresolved startup dialogs. Syntax and existing tests passed afterward. A fresh live run of the modified script remains pending; the individual agent checks above are separate results.

## Wake timing

The first dedicated scout wrote its report **22.0 seconds after prompting**. Its completion turn was processed **271.2 seconds after dispatch**, including time while the coordinator handled another request. This is not an isolated notification-latency benchmark.

## Private-repository preparation

The documented editable installation passed in a fresh project-local environment, the installed CLI reported `0.2.0`, and the 13 existing tests passed in 7.97 seconds. Python/shell syntax, README-relative links and launcher argument/environment smoke checks passed. A local wheel built with its MIT license included; source-checkout runtime remains the supported setup. A credential-pattern/artifact scan found no matches in 25 current files and 42 existing-history blobs, and the local-only ignore checks passed. This pattern scan is not a substitute for a complete pre-publication privacy review. Evidence is under local `state/evidence/release-prep/`.

## Remaining live checks

1. Find the root cause of the earlier worker-start failure ("pane not an available shell"). Later workflows started normally; it is not proven fixed.
2. Detect kiro-cli's trust-all startup confirmation instead of relying on Herdr's ready state, which reported ready at that screen.
3. Verify a draft-safe notification transport and repeat the unsent-draft test with the owner present.
4. Rerun the modified live-check script end to end; verify repeat runs and blocked-tab handling.
5. Exercise `bin/setup --install` on clean macOS, Linux, WSL 2 and native Windows machines; so far it has only run against isolated fake tools and installers. Linux, WSL and native Windows remain unverified with real agents.
6. Restart the coordinator in a new pane and run `crew rebind` against a live watcher, and run a real two-project task pair through `crew merge`; both were verified only with a fake Herdr.

See [release readiness](RELEASE_READINESS.md) before changing repository visibility.
