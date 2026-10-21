# Public-release readiness

The repository remains **private**. Preparing the files below is not authorization to make it public or publish a package.

## Prepared

- Student-focused README, quick start, architecture and fair firstmate comparison.
- Credits and links for Kun Chen, Herdr and the external tools.
- MIT license for original StudentCrew code, contribution guidance and security notes.
- No third-party runtime Python dependencies.
- CI for existing tests on Ubuntu, macOS and Windows (Python 3.11/3.13), with fixed action commits and read-only repository access.
- Local-only state, credentials, build artifacts and personal overrides excluded from Git.
- Honest live-validation results and known limitations.

## Before making the repository public

- [x] Complete a real build → review → approved integration → cleanup run (`agy-folder-trust` and `student-readme`, merged at `df1befa`).
- [ ] Find the root cause of the earlier "pane not an available shell" worker-start failure; later runs started normally, but it is not proven fixed.
- [ ] Prove notification delivery preserves an unsent owner draft, including the actual coordinator launch mode.
- [ ] Rerun the modified live-check script and verify repeated runs and approval handling.
- [x] Latest CI run green: [run 39679191824](https://github.com/PelegHarnof/StudentCrew/actions/runs/39679191824) on `45791a5` (Ubuntu, macOS, Windows × Python 3.11, 3.13; fixture checks, not real installs or live agents). Recheck for the exact commit to be published.
- [ ] Repeat a credential and personal-data review across the exact history and files to be published; preserve any required third-party notices.
- [x] Permission defaults confirmed by the owner: automatic AGY worktree trust (live-probed, tool approvals unchanged) and Kiro `--trust-all-tools`.
- [ ] Detect kiro-cli's trust-all startup confirmation; Herdr currently reports ready at that screen.
- [ ] Exercise `bin/setup --install` on clean macOS, Linux, WSL 2 and native Windows machines; it has only run against fake tools so far, and live Linux/Windows support remains unverified.
- [ ] Enable private vulnerability reporting and document supported versions.
- [ ] Obtain the owner's explicit decision to change visibility. Keep it private until then.

A standalone wheel is not currently the supported runtime distribution: the coordinator uses configuration and prompts from a source checkout. Do not publish to PyPI as part of this preparation.
