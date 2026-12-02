# Automatic updates without terminal input

The default `codex-queue` wake mode sends worker notices directly to the
coordinator's Codex session. Your draft stays in the input for you to send.

## Launch and delivery

Use the normal optional `crew` shortcut: outside Herdr it opens the StudentCrew session; inside its shell, run `crew` again. Alternatively, run `bin/coordinator` from a Herdr shell.

The launcher starts a dedicated Codex app server on an authenticated `127.0.0.1` connection and connects the interactive UI to it. This keeps Herdr's environment attached to the correct coordinator, rather than borrowing another chat's shared server. A random token is passed through a private temporary file, never stored as plaintext in task records. The launcher stops its server and removes the temporary credentials when its UI exits.

The watcher uses a fresh final report to mark a task complete. If the worker
goes idle before its report appears, the watcher gives it 120 seconds by
default before sending an attention notice. Adjust `report_grace_seconds`
in your [local configuration](CONFIGURATION.md#personal-overrides).

The legacy `wake.mode: herdr` override submits terminal input and can interfere
with an unfinished draft.

## Resume after a restart

From a Herdr shell, run `./bin/coordinator resume <session-id>`. In the resumed
coordinator chat, ask it to run `./bin/crew rebind` so the watcher can deliver
any queued notices to that session. `./bin/crew status` shows whether updates
are still queued.
