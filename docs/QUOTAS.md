# Kiro and AGY allowances

```sh
./bin/crew quota
./bin/crew quota --agent kiro --refresh --json
```

StudentCrew includes narrow Python readers derived from the MIT
[CodexBar project](https://github.com/steipete/CodexBar).
No CodexBar app, Swift build, Homebrew package or new login is required.

- Kiro: reads the existing CLI identity from SQLite in read-only mode and calls
  its regional GetUsageLimits endpoint. Redirects are refused and credentials
  never enter task records or output. If that path is unavailable, the reader
  checks CLI help and explicitly runs the V2 built-in `/usage` command. It never
  sends `/usage` to V3 as an ordinary model prompt. The reader implements no token
  refresh or billing-setting changes; the CLI fallback uses the installed CLI's
  normal authentication. The display covers included credits, not permission to
  spend paid overage. Ambiguous bonus accounting is unknown.
- AGY: runs `agy -p /usage --output-format json`, a structured usage command,
  and reads group/window balances. This does not run a model turn. The default
  Gemini profile uses the exact `Gemini Models` quota group. Custom models must
  set their own matching `quota_group`; the reader does not guess.

Normalized balances are cached in ignored `state/quota-*.json` for 60 seconds,
with an upper TTL of 300 seconds. Tokens, account names, email addresses and raw
responses are not cached. `unknown` is separate from zero. Expired zero-balance
windows do not block a new dispatch.

Before creating a worktree, dispatch checks the selected profile's allowance.
A known exhausted included allowance refuses that dispatch. Unknown usage lets
work proceed with a visible note. There is no automatic model downgrade, usage
purchase or silent provider switch. Parallel workers can spend allowance after
a check; this is a routing aid, not a billing reservation system.

`config/agents.local.json` can override:

```json
{
  "quota": {"check_before_spawn": true, "cache_seconds": 60}
}
```

The implementation intentionally excludes a menu-bar interface, Codex tracking,
browser-cookie scraping and general token telemetry. Provider format changes
fail to unknown. Source versions and licenses are in [third_party](../third_party/README.md).
