# Configuration and permissions

The defaults are [config/agents.json](../config/agents.json). Routing is written
in [config/routes.md](../config/routes.md); task briefs use [prompts/](../prompts).
Both AGY profiles default to Gemini 4 Hydrogen (High). Run `agy models` to
list the model IDs available to your signed-in account before overriding a
profile. StudentCrew delegates through Google’s official CLI. See
[Antigravity’s delegation guidance](https://antigravity.google/docs/faq/#can-i-use-antigravity-cli-headless-mode-from-another-harness-or-share-accounts).

## Personal overrides

Use ignored `config/agents.local.json` rather than putting personal configuration
in a commit. Agent profiles merge by name; replacing a profile replaces its whole
definition. Other top-level settings replace the corresponding default object.
For example:

```json
{
  "agents": {
    "kiro": {
      "kind": "kiro",
      "args": ["chat", "--v3", "--model", "claude-opus-5.5", "--effort", "xhigh"],
      "start_timeout_ms": 60000
    }
  },
  "quota": {"check_before_spawn": true, "cache_seconds": 60},
  "archive": {"max_bytes": 134217728, "max_file_bytes": 262144}
}
```

The example restores Kiro’s usual workspace and tool prompts. Custom AGY
profiles need the exact `quota_group` from `crew quota`.

## Kiro worker permissions

StudentCrew opens a local Kiro V3 session with Claude Opus 5.5 at XHigh effort.
The worker receives its brief once Herdr reports it ready.

- `--trust-workspace` skips the folder prompt for that launch and lets Kiro load
  the worktree’s configuration, including its hooks and MCP servers.
- `--trust-all-tools` preapproves tool actions for the session. Kiro’s deny rules
  still apply. A worktree isolates Git changes and provides no OS sandbox.

Use the default profile with repositories whose Kiro configuration you trust.
The personal override above lets Kiro ask for workspace and tool approvals.
See [Kiro’s permissions documentation](https://kiro.dev/docs/cli/chat/permissions/).

## Default permissions

| Component | Default behavior |
| --- | --- |
| Codex coordinator | Keeps its own sandbox and approval controls. Worktree or Herdr socket access may need a grant there. |
| Kiro | Local V3 with workspace and tool trust for the worker session. |
| AGY | Keeps tool approvals. Exact crew worktrees are added to folder trust; this does not change tool permissions. |
| `agy-unattended` | Skips AGY tool approvals; use only for a task explicitly authorized to run that way. |
| Native Computer Use | Available only on selected AGY test tasks, with explicit app bundle IDs and finite budgets. It is not an OS sandbox for the worker. |

Workers never push or open PRs. The coordinator waits for merge approval and
pushes only when authorized. Worktrees isolate edits, not permissions.

Set `trust_agy_worktrees` to `false` to require folder-trust prompts for each
worktree. [AGY trust](AGY_TRUST.md) documents exact paths, backups and concurrency.
Normal notification delivery uses `wake.mode: codex-queue`. The legacy `herdr`
override types into the terminal input and can interfere with drafts; it is not
the default. [Notifications](NOTIFICATIONS.md) covers binding and recovery.

## Locations

| Environment variable | Purpose |
| --- | --- |
| `CREW_HOME` | Checkout-like home containing `config/`, `prompts/` and ignored `state/` |
| `CREW_WORKTREES` | Worker worktree directory; defaults to `~/.studentcrew/worktrees` |
| `CREW_PYTHON` | Explicit Python 3.11+ for the launchers |
| `AGY_SETTINGS_PATH` | Override the settings file used for worktree-trust updates |
| `CREW_PRIVATE_DIR` | Override private AGY settings-backup storage |

The coordinator launcher manages its own temporary Codex connection credentials;
do not copy them into configuration. [Preservation](PRESERVATION.md) and
[quota readers](QUOTAS.md) describe their separate storage and limits.

## Local data

Task records, allowance caches, and report archives stay in the checkout's
Git-ignored `state/` directory. Worker worktrees default to
`~/.studentcrew/worktrees`. Move screenshots and other evidence to a location
you choose before cleanup. Worker prompts and app test results can reach the
selected provider. [Storage and cleanup](PRESERVATION.md) · [Security](../SECURITY.md)
