# Automatic AGY Worktree Trust

StudentCrew automatically registers newly created git worktrees in Google Antigravity's (`agy`) trusted workspaces list so that AGY tasks and reviewers start up without blocking on the interactive folder trust dialog.

## Scope

- **Crew-created worktrees only**: Automatic registration applies strictly to worktrees created and managed by StudentCrew—including worker branches (`crew/<id>`), external repositories passed via `--repo`, and automatic review runs.
- **Standalone AGY untouched**: Invoking `agy` manually or independently in outside repositories or directories retains standard AGY behavior; StudentCrew does not modify settings for non-Crew folders.
- **Per-worktree trust**: StudentCrew records only the concrete, canonical worktree path (`Path.resolve()`). It never registers wildcards, entire parent directories, home directories, or root.
- **Same path for Herdr and AGY**: new worktrees are created under the resolved `CREW_WORKTREES` folder, so the cwd Herdr gives the agent's tab is exactly the path that was trusted, even if that folder is reached through a symlink. This was checked with a symlinked folder in an isolated fixture, not in a live AGY run.
- **Entries stay**: `crew done` does not remove a worktree's entry from `trustedWorkspaces`; the path no longer exists afterwards.

## Tool Permissions & Sandboxing

- **Folder trust is not a sandbox**: Registering a worktree in `trustedWorkspaces` tells AGY that the workspace is acknowledged. It does **not** create a sandbox or grant permissions.
- **AGY tool permissions remain unchanged**: Existing AGY tool permissions (such as `toolPermission` settings, confirmation prompts for command execution, or file modifications) remain strictly as configured. The normal `agy` profile still requires user confirmation for sensitive tool actions; folder trust adds no bypass flag (`--dangerously-skip-permissions`) or blanket approval.
- **Separate from Kiro's tool trust**: The `kiro` profile runs with `--trust-all-tools` by default. That is a Kiro launch argument in `config/agents.json`, unrelated to AGY folder trust, and it does not change AGY's or Codex's permissions.

## Storage & Private Backups

- **Settings path**: Settings are read from and written to AGY's standard settings file:
  ```
  ~/.gemini/antigravity-cli/settings.json
  ```
  (`%USERPROFILE%\.gemini\antigravity-cli\settings.json` on Windows), specifically under the `trustedWorkspaces` array.
- **Safe updates & permissions**:
  - StudentCrew resolves a settings symlink before locking and updating its target. The symlink stays in place.
  - Updates are atomic: replacement files are created via `tempfile.mkstemp` (sibling temporary names), flushed and fsynced, and replaced atomically. On macOS/Linux they start as `0o600` and are set to the original file's mode with `fchmod` before writing. Windows has no such modes: the file inherits its folder's ACL, and a replacement can be retried briefly if another program holds the file open.
  - Temporary files are guaranteed to be cleaned up on failure.
  - Existing file permissions (e.g. `0o600`) are preserved.
  - Concurrent StudentCrew writers are serialized using an exclusive file lock (`settings.json.lock`).
  - Idempotent: If a worktree path is already registered, no modification or backup is made.
  - Fail-safe: If the file is malformed JSON, has unexpected types, or contains non-string entries in `trustedWorkspaces`, StudentCrew preserves the file untouched and raises an error rather than overwriting or resetting it.
- **Automatic backups**:
  - Before any modification is made, a timestamped snapshot of `settings.json` is saved to:
    ```
    state/private/agy-trust-backups/<timestamp>Z-settings.json
    ```
  - Backups are created via `tempfile.mkstemp`, flushed/fsynced, and stored in ignored private Crew state (`state/` is git-ignored) with `0o600` permissions on macOS/Linux.
  - On native Windows, chmod cannot make a file private, so backups go to `%LOCALAPPDATA%\StudentCrew\private\agy-trust-backups\` instead. They are only as private as that per-user profile folder's ACL (normally your account, SYSTEM and Administrators); StudentCrew does not set ACLs. `CREW_PRIVATE_DIR` overrides the location on any platform.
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

StudentCrew locks `settings.json.lock` to serialize concurrent Crew workers updating `settings.json`: `fcntl.flock` on macOS/Linux (waits as long as needed), and on native Windows `msvcrt.locking` on the file's first byte, waiting at most 30 seconds before failing with an error. The Windows path is covered by CI fixture tests, not by a live AGY run.

Under the lock, StudentCrew snapshots the exact bytes of `settings.json` (or notes its absence). Immediately before replacing the target file, StudentCrew verifies that the current target still matches that snapshot byte-for-byte (or remains absent for initial creation). If an uncoordinated external writer modified or created the file during registration, StudentCrew aborts clearly to prevent lost updates.

However, because noncooperating processes outside StudentCrew may write to `settings.json` directly without acquiring `settings.json.lock`, the narrow window between byte verification and atomic file replacement cannot fully serialize uncoordinated external writers.
