# Automatic AGY Worktree Trust

StudentCrew automatically registers newly created git worktrees in Google Antigravity's (`agy`) trusted workspaces list so that AGY tasks and reviewers start up without blocking on the interactive folder trust dialog.

## Scope

- **Crew-created worktrees only**: Automatic registration applies strictly to worktrees created and managed by StudentCrew—including worker branches (`crew/<id>`), external repositories passed via `--repo`, and automatic review runs.
- **Standalone AGY untouched**: Invoking `agy` manually or independently in outside repositories or directories retains standard AGY behavior; StudentCrew does not modify settings for non-Crew folders.
- **Per-worktree trust**: StudentCrew records only the concrete, canonical worktree path (`Path.resolve()`). It never registers wildcards, entire parent directories, home directories, or root.

## Tool Permissions & Sandboxing

- **Folder trust is not a sandbox**: Registering a worktree in `trustedWorkspaces` tells AGY that the workspace is acknowledged. It does **not** create a sandbox or grant permissions.
- **Tool permissions remain unchanged**: Existing tool permissions (such as `toolPermission` settings, confirmation prompts for command execution, or file modifications) remain strictly as configured. Normal AGY profiles still require user confirmation for sensitive tool actions; no bypass flags (`--dangerously-skip-permissions`) or blanket approvals are applied to standard profiles.

## Storage & Private Backups

- **Settings path**: Settings are read from and written to AGY's standard settings file:
  ```
  ~/.gemini/antigravity-cli/settings.json
  ```
  specifically under the `trustedWorkspaces` array.
- **Safe updates & permissions**:
  - Updates are atomic (written to a temporary file in the same directory, then replaced).
  - Existing file permissions (e.g. `0o600`) are preserved.
  - Concurrent StudentCrew writers are serialized using an exclusive file lock (`settings.json.lock`).
  - Idempotent: If a worktree path is already registered, no modification or backup is made.
  - Fail-safe: If the file is malformed JSON or has unexpected types, StudentCrew preserves the file untouched and raises an error rather than overwriting or resetting it.
- **Automatic backups**:
  - Before any modification is made, a timestamped snapshot of `settings.json` is saved to:
    ```
    state/private/agy-trust-backups/<timestamp>Z-settings.json
    ```
  - Backups are stored in ignored private Crew state (`state/` is git-ignored) with restricted permissions (`0o600`).
  - Backups are never committed to git or exposed in task reports.

## Configuration & Opt-out

Automatic AGY worktree trust is enabled by default (`"trust_agy_worktrees": true`).

To disable this behavior and require manual interactive folder trust prompts for every AGY worktree, set `"trust_agy_worktrees": false` in `config/agents.local.json` (or `config/agents.json`):

```json
{
  "trust_agy_worktrees": false
}
```

When disabled, AGY starts with standard behavior and Herdr/the watcher will report any blocking startup trust prompt.

## Concurrency Note

StudentCrew uses POSIX file locking (`fcntl.flock`) on `settings.json.lock` to serialize concurrent Crew workers updating `settings.json`. However, external processes outside StudentCrew that modify `settings.json` directly without acquiring this lock will not be serialized by it.
