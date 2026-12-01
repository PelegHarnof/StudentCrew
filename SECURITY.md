# Security

StudentCrew coordinates external coding agents. Their tools can read files, run commands and change repositories according to their configured permissions. Isolated worktrees protect concurrent edits; they are not a security sandbox.

## Supported versions

Security fixes target `main`. Use the latest default branch when reporting.

## Reporting a vulnerability

Report vulnerabilities privately, not in a public issue:

1. If the repository's **Security** tab offers **Report a vulnerability**, use it. This is GitHub's [private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability).
2. If that option is not shown, open an issue that asks for a private contact and says only that you have a security report. Don't include details, logs or reproduction steps.

Never put credentials, tokens or private data in an issue, pull request or report attachment. If a secret has been exposed, revoke it at the provider first.

## Defaults to be aware of

- The `kiro` profile trusts the worktree's configuration for one launch and uses `--trust-all-tools`. Kiro can run approved tool actions, including commands and file edits, without asking each time. Use this profile with repositories whose Kiro configuration you trust. [Kiro worker permissions](docs/CONFIGURATION.md#kiro-worker-permissions).
- The regular AGY profile requests [Auto mode](https://antigravity.google/docs/cli/modes/),
  which can approve workspace edits and safe commands on supported setups.
  StudentCrew separately registers each exact crew worktree as a trusted AGY
  folder. The `agy-unattended` profile skips tool approvals and requires
  explicit consent per task. [AGY trust](docs/AGY_TRUST.md).
- Codex keeps its own sandbox.
- Notifications default to Codex's message queue through an authenticated loopback connection dedicated to this coordinator. The launcher keeps its random token in a temporary private file and removes it when the coordinator exits. Delivery failures remain queued; there is no fallback to typing into the terminal. An explicit legacy `wake.mode: herdr` setting still types into the input. Unattended wake-up and owner-confirmed draft preservation passed live; [validation scope](docs/LIVE_RESULTS.md) records remaining gaps.
- Kiro allowance checks read existing CLI credentials in read-only mode and send
  usage requests only to allowlisted regional endpoints, refusing redirects.
  When a balance is unknown, check `/usage` in your Kiro tab. AGY uses its
  built-in structured usage command. Only normalized balances are cached; tokens
  and account identity are not. These checks are not a hard billing cap.
- Native Computer Use is opt-in for selected AGY test apps. The adapter accepts
  only exact app-use consent for an already selected app; unknown forms decline.
  It preserves the controller's restrictions and user stop requests. The signed
  controller process runs outside the Codex tool sandbox, and app scoping is not
  an OS security boundary for a worker with shell access. [Details](docs/COMPUTER_USE.md).
- Unexpected sign-in, folder, tool or OS-privacy prompts should remain for the
  owner. Per-task native app-use consent is limited to the scope described above.

## Local data

Keep credentials in the agents' own authentication stores. Keep environment files, screenshots, local databases, raw reports and personal overrides in the ignored `private/`, `local/`, `state/`, `.crew/` or `config/agents.local.json` locations. Don't put secrets in task briefs or tracked configuration. Deleting a file does not remove it from Git history.

The worker's selected provider receives task content and tool results; native
Computer Use can send screenshots and accessibility text to AGY. This is not an
offline-only processing guarantee. Reports retained in the bounded archive can
contain project details. Save or remove sensitive evidence deliberately; Git
ignore rules keep files out of ordinary commits, not out of provider context or
other backup software. [Preservation](docs/PRESERVATION.md) explains retention.
