# Validation

GitHub Actions runs the automated suite on macOS, Linux, and native Windows
using Python 3.11 and 3.13. The suite uses temporary Git repositories and
simulated agents. The repository job checks documentation, configuration,
source and wheel contents, license notices, and Git history for common secrets.

| Environment | Coverage |
| --- | --- |
| macOS (Apple Silicon) | Automated fixtures and live crew workflow |
| Linux (Ubuntu) | Automated fixtures and launcher checks |
| Windows via WSL 2 | Linux setup route |
| Native Windows | Automated fixtures and launcher checks. Experimental |

## Live macOS checks

- A builder completed a task, an Antigravity worker reviewed it in a separate
  tab, and the coordinator merged the approved change.
- Antigravity CLI 1.5.21 displayed Auto mode with the packaged launch flags.
  This startup check sent no model prompt.
- Worker reports woke the coordinator without submitting its unfinished draft.
  A separate local-server test verified retaining notices through a connection
  failure and delivering them after rebinding.
- The AGY bridge read a native app screen, clicked controls, and verified
  results in a Mac app and an iPhone Simulator app.
- Allowance checks used provider-reported balances. The current Kiro reader
  reports an unknown balance when the existing CLI identity is unavailable.

The Kiro V3 launch arguments and automatic brief delivery have fixture
coverage. Kiro CLI 3.8.0 help confirms the configured flags. A signed-in
live worker run is needed to verify the updated profile end to end. Clean
installs, a full interactive Herdr restart, paired physical iPhone app flows,
and live Linux and Windows agent workflows remain outside this coverage.

[Setup](SETUP.md) · [Computer Use](COMPUTER_USE.md) · [CI workflow](../.github/workflows/ci.yml)
