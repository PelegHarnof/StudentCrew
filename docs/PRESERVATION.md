# What cleanup keeps

`crew done <id>` saves each worker's brief and report, including its reviewer's,
before closing tabs or removing the worktree. `crew report <id>` falls back to
those copies after cleanup. Each immutable snapshot includes hashes and a
manifest that marks missing reports; missing text never becomes an implied pass.

Defaults: **128 MiB total**, **256 KiB per file**. Only small brief/report text is
copied. Entire projects, dependency folders, builds, images and videos are not
archived. Extra `.crew` evidence stops normal cleanup until it is moved to lasting
storage; `--force` explicitly discards that extra material. Even `--force` does
not bypass the report archive's capacity or symlink checks.

At the storage cap, cleanup stops and leaves the original worktree and tabs in
place. There is no automatic pruning. Move older archive folders to another disk
or explicitly increase the budget, then retry. Archive paths are recorded in task
JSON; to keep old reports available through `crew report`, retain those paths or
restore the folders there. `crew archives` reports usage.

Personal limits go in ignored `config/agents.local.json`, for example:

```json
{
  "archive": {"max_bytes": 67108864, "max_file_bytes": 262144}
}
```

This preserves the small account of what a worker did. It is not a backup of
ignored project data, a chat transcript archive or a substitute for Git. Existing
worktrees and old research are not moved or deleted by this feature.
