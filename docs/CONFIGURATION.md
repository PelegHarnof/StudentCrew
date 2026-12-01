# Configuration and permissions

The defaults are [config/agents.json](../config/agents.json). Routing is written
in [config/routes.md](../config/routes.md); task briefs use [prompts/](../prompts).
Both AGY profiles default to Gemini 4 Hydrogen (High). Run `agy models` to
list the model IDs available to your signed-in account before overriding a
profile.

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
      "args": ["chat", "--model", "claude-opus-5.5"],
      "start_timeout_ms": 60000
    }
  },
  "quota": {"check_before_spawn": true, "cache_seconds": 60},
  "archive": {"max_bytes": 134217728, "max_file_bytes": 262144}
}
```

This Kiro override restores per-tool approvals by leaving out
`--trust-all-tools`. Supply a model available to your account. Custom AGY profiles
need the exact `quota_group` from `crew quota` to apply exhaustion checks to that
group; StudentCrew does not infer which allowance a model consumes.

## Default permissions

| Component | Default behavior |
| --- | --- |
| Codex coordinator | Keeps its own sandbox and approval controls. Worktree or Herdr socket access may need a grant there. |
| Kiro | Uses `--trust-all-tools`. Its first confirmation can still require action in its tab; StudentCrew does not reliably detect that screen. |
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
