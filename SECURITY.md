# Security

StudentCrew coordinates external coding agents. Their tools can read files, run commands and change repositories according to their configured permissions. Isolated worktrees protect concurrent edits; they are not a security sandbox.

## Local information

Keep credentials in the agents' supported authentication stores. Keep environment files, screenshots, local databases, raw reports and personal overrides in the ignored `private/`, `local/`, `state/`, `.crew/` or `config/agents.local.json` locations as appropriate.

Do not include secrets in task briefs, tracked configuration, issues or terminal screenshots. Git history can retain files after deletion. If a credential is exposed, revoke it at the provider and coordinate any history cleanup with the owner; do not silently rewrite history.

## Permissions and notifications

Default profiles retain their normal approval behavior. Do not automatically answer an unexpected folder, sign-in or tool prompt. The proposed permanent full-permission defaults have not been applied.

Notification delivery through a terminal input may interact with an unsent draft. Draft preservation is not yet verified. Treat the `codex-queue` transport as requiring a real compatibility check with the coordinator session before relying on it.

## Reporting

While this repository is private, report security concerns directly to its owner through an existing private channel. Do not post credentials or sensitive reproduction data in an issue. Before public release, enable and document GitHub private vulnerability reporting and a supported-version policy.
