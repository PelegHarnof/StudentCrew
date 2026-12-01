# What cleanup keeps

Cleanup is optional. Use `crew done <id>` once you're finished with a task and
want to close its tabs and reclaim the worktree's disk space. Commit or merge
changes you want to keep and save any screenshots or other evidence first.
Keep the worktree while you're still inspecting or rerunning the task.

`crew done <id>` checks for uncommitted work, Git-ignored files outside `.crew`,
extra task evidence, and archive space before closing worker and reviewer tabs. It waits for the worker processes
it observed, checks the worktree again, and archives the final briefs and reports
before removing the worktree. `crew report <id>` reads those copies after
cleanup. Each snapshot includes hashes and marks any missing reports.

The default archive limits are **128 MiB total** and **256 KiB per file**. The
archive holds small text files. Worktrees, evidence and AGY trust backups use
separate storage. Use Git for project changes and save builds,
images and videos separately. `--force` authorizes discarding uncommitted work, ignored files, and extra evidence. Process shutdown, archive limits and symlink checks still
apply.

If shutdown fails or new evidence appears while the worker is stopping,
StudentCrew keeps the worktree. Some tabs may already have closed. Inspect the
files and retry cleanup when ready. If the archive is full, move older snapshots
to another disk or increase the limit before retrying. StudentCrew keeps old
snapshots until you move or remove them. Restore moved snapshots to their original
paths to read them through `crew report`. `crew archives` reports usage.

Set personal limits in ignored `config/agents.local.json`.

```json
{
  "archive": {"max_bytes": 67108864, "max_file_bytes": 262144}
}
```
