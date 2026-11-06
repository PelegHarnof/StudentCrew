# Automatic updates without terminal input

The default `codex-queue` wake mode sends worker notices directly to the coordinator's Codex session. It does not submit keystrokes to the input where you compose a message. Automatic unattended wake-up and user-confirmed preservation of an unfinished draft passed in a real Herdr terminal on November 4. Isolated authenticated server restart and queue recovery also passed; that is a separate check from restarting the full interactive Herdr coordinator.

## Launch and delivery

Use the normal optional `crew` shortcut: outside Herdr it opens the StudentCrew session; inside its shell, run `crew` again. Alternatively, run `bin/coordinator` from a Herdr shell.

The launcher starts a dedicated Codex app server on an authenticated `127.0.0.1` connection and connects the interactive UI to it. This keeps Herdr's environment attached to the correct coordinator, rather than borrowing another chat's shared server. A random token is passed through a private temporary file, never stored as plaintext in task records. The launcher stops its server and removes the temporary credentials when its UI exits.

When this coordinator dispatches its first worker, its session ID and local connection are passed to the watcher. After a restart, run `crew rebind` inside the destination coordinator to update both together and preserve undelivered notices. If you specify another pane while using queued delivery, `crew rebind` rejects the request and keeps the current binding. A missing or expired binding leaves notices queued for retry. A watcher that was already running before the queue upgrade must be stopped in its `crew:watch` tab, then restarted with `crew rebind`.

The explicit legacy `wake.mode: herdr` override remains available for compatibility, but it submits terminal input and can interfere with an unfinished draft. It is not the new default.

Herdr can briefly mark AGY idle while background work continues. The watcher
uses the fresh final report as the completion contract. Missing reports receive
a configurable `report_grace_seconds` interval (default 120 seconds) before one
attention notice is sent. A late report still completes the task without a new
working-state transition. Follow-ups cannot reuse an unchanged earlier report.
New shell panes get a bounded startup retry only when Herdr explicitly reports
that the pane is not yet an available shell and no existing agent occupies it.

Codex must expose the flags checked by `bin/setup`: remote UI connections, authenticated app-server listeners, and remote queue delivery. Launcher arguments such as `resume <session-id>` are still forwarded. Connection overrides (`--remote` and `--no-daemon`) conflict with this managed connection and are rejected.

## Live check when requested

After launching inside Herdr, tell the coordinator **"start testing queued notifications"**. Do not claim the checks below from unit tests or source inspection.

1. Verify the current coordinator's binding with `crew status` and, after a restart, `crew rebind`. Do not retarget a different coordinator that is still being used.
2. Dispatch a small AGY scout with a written report and a short delay. End the coordinator turn while the worker runs.
3. Leave the terminal untouched. Verify completion automatically wakes the coordinator and it reads the report without a manual key press.
4. Run another delayed completion while the user types an unfinished, recognizable draft. The draft must not be submitted, combined with the worker notice, or lost. Only the user's own Send/Enter should submit it.
5. Repeat with two completions close together and inspect queued updates after a coordinator restart. Check for missing or duplicated notices and correct delivery to the resumed coordinator. Automated fixtures cover delayed reports and close completions across a fresh watcher process; the isolated native-server check covers connection failure, retained notices, resume and delivery on a new authenticated binding.

If a check fails, retain the diagnostic and queued notices. Do not restore unsafe terminal injection as an automatic fallback. The live test should use only its disposable task and should not change the user's projects.
