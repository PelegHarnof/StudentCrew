# Security

StudentCrew coordinates external coding agents. Their tools can read files, run commands and change repositories according to their configured permissions. Isolated worktrees protect concurrent edits; they are not a security sandbox.

## Supported versions

StudentCrew runs from a source checkout and publishes no packaged releases. Security fixes go to the latest commit on `main`; other branches and older versions are not maintained. Update your checkout before reporting.

## Reporting a vulnerability

Report vulnerabilities privately, not in a public issue:

1. If the repository's **Security** tab offers **Report a vulnerability**, use it. This is GitHub's [private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability).
2. If that option is not shown, open an issue that asks for a private contact and says only that you have a security report. Don't include details, logs or reproduction steps.

Never put credentials, tokens or private data in an issue, pull request or report attachment. If a secret has been exposed, revoke it at the provider first.

## Defaults to be aware of

- The `kiro` profile runs with `--trust-all-tools`, so Kiro runs commands and edits files without per-tool confirmation. To restore approvals, override the profile in `config/agents.local.json` (see the README).
- AGY keeps its tool approvals. StudentCrew registers each exact crew worktree as a trusted AGY folder; this skips only the folder-trust dialog ([details](docs/AGY_TRUST.md)). The `agy-unattended` profile skips tool approvals and should be used only with explicit consent per task.
- Codex keeps its own sandbox.
- Notifications default to Codex's message queue through an authenticated loopback connection dedicated to this coordinator. The launcher keeps its random token in a temporary private file and removes it when the coordinator exits. Delivery failures remain queued; there is no fallback to typing into the terminal. An explicit legacy `wake.mode: herdr` setting still types into the input. Draft preservation in the new route awaits live verification.
- Don't answer an unexpected folder, sign-in or tool prompt automatically.

## Local data

Keep credentials in the agents' own authentication stores. Keep environment files, screenshots, local databases, raw reports and personal overrides in the ignored `private/`, `local/`, `state/`, `.crew/` or `config/agents.local.json` locations. Don't put secrets in task briefs or tracked configuration. Deleting a file does not remove it from Git history.
