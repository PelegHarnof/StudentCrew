# Public-release readiness

The repository remains **private**. Preparing the files below is not authorization to make it public or publish a package.

## Prepared

- Student-focused README, quick start, architecture and fair firstmate comparison.
- Credits and links for Kun Chen, Herdr, Keli Wen and the external tools.
- MIT license for original StudentCrew code, contribution guidance and security notes.
- No third-party runtime Python dependencies.
- Minimal CI for existing tests, with fixed action commits and read-only repository access.
- Local-only state, credentials, build artifacts and personal overrides excluded from Git.
- Honest live-validation results and known limitations.

## Before making the repository public

- [ ] Resolve worker startup and complete a real build → review → approved integration → cleanup run.
- [ ] Prove notification delivery preserves an unsent owner draft, including the actual coordinator launch mode.
- [ ] Rerun the modified live-check script and verify repeated runs and approval handling.
- [ ] Confirm the latest CI run is green and review its logs.
- [ ] Repeat a credential and personal-data review across the exact history and files to be published; preserve any required third-party notices.
- [ ] Confirm any permanent permission defaults with the owner and test the chosen scope.
- [ ] Exercise the documented setup on a clean machine; live Linux support remains unverified.
- [ ] Enable private vulnerability reporting and document supported versions.
- [ ] Obtain the owner's explicit decision to change visibility. Keep it private until then.

A standalone wheel is not currently the supported runtime distribution: the coordinator uses configuration and prompts from a source checkout. Do not publish to PyPI as part of this preparation.
