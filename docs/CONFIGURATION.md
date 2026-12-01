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
      "args": ["chat", "--v3", "--model", "claude-opus-5.5", "--effort", "high"],
      "start_timeout_ms": 60000
    }
  },
  "quota": {"check_before_spawn": true, "cache_seconds": 60},
  "archive": {"max_bytes": 134217728, "max_file_bytes": 262144}
}
```

The example changes Kiro's initial effort and keeps the V3 launch and Claude Opus 5.5 default. Custom
AGY profiles need the exact `quota_group` from `crew quota`.

## Kiro Autonomous mode

StudentCrew opens Kiro CLI 3 in a local V3 tab with Claude Opus 5.5 as the
default model. Complete any sign-in or workspace prompt, then enter
`/autonomous on`. Check that Kiro shows Autonomous as active and the expected
model in `/model`, then tell the coordinator or run `./bin/crew start-kiro <id>`
from a Herdr shell. Until that
step, StudentCrew holds the task brief. If Kiro reports it cannot enable its
sandbox, address the prerequisite in Kiro before starting the task.

Kiro’s command sandbox covers agent shell commands and their child processes.
Built-in file tools and remote MCP servers follow Kiro’s own permissions.
See [Kiro’s Autonomous command](https://kiro.dev/docs/cli/reference/slash-commands/#autonomous).

## Default permissions

| Component | Default behavior |
| --- | --- |
| Codex coordinator | Keeps its own sandbox and approval controls. Worktree or Herdr socket access may need a grant there. |
| Kiro | Local V3 session with Autonomous enabled by the owner before the task is sent. |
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
