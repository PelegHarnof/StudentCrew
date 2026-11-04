# Automatic updates without terminal input

The default `codex-queue` wake mode sends worker notices directly to the coordinator's Codex session. It does not submit keystrokes to the input where you compose a message. Updates should wake an unattended coordinator without a manual inbox check. That behavior and preservation of a real unfinished draft remain live-test criteria, not completed validation claims.

## Launch and delivery

Use the normal optional `crew` shortcut: outside Herdr it opens the StudentCrew session; inside its shell, run `crew` again. Alternatively, run `bin/coordinator` from a Herdr shell.

The launcher starts a dedicated Codex app server on an authenticated `127.0.0.1` connection and connects the interactive UI to it. This keeps Herdr's environment attached to the correct coordinator, rather than borrowing another chat's shared server. A random token is passed through a private temporary file, never stored as plaintext in task records. The launcher stops its server and removes the temporary credentials when its UI exits.

When this coordinator dispatches its first worker, its session ID and local connection are passed to the watcher. `crew rebind` updates both together after a coordinator restart and preserves undelivered notices. A missing or expired binding stops delivery and leaves notices queued for retry; it never switches to terminal typing. A watcher that was already running before this upgrade must be stopped in its `crew:watch` tab, then restarted with `crew rebind`.

The explicit legacy `wake.mode: herdr` override remains available for compatibility, but it submits terminal input and can interfere with an unfinished draft. It is not the new default.

Codex must expose the flags checked by `bin/setup`: remote UI connections, authenticated app-server listeners, and remote queue delivery. Launcher arguments such as `resume <session-id>` are still forwarded. Connection overrides (`--remote` and `--no-daemon`) conflict with this managed connection and are rejected.

## Live check when requested

After launching inside Herdr, tell the coordinator **"start testing queued notifications"**. Do not claim the checks below from unit tests or source inspection.

1. Verify the current coordinator's binding with `crew status` and, after a restart, `crew rebind`. Do not retarget a different coordinator that is still being used.
2. Dispatch a small AGY scout with a written report and a short delay. End the coordinator turn while the worker runs.
3. Leave the terminal untouched. Verify completion automatically wakes the coordinator and it reads the report without a manual key press.
4. Run another delayed completion while the user types an unfinished, recognizable draft. The draft must not be submitted, combined with the worker notice, or lost. Only the user's own Send/Enter should submit it.
5. Repeat with two completions close together and inspect the queued updates after a coordinator restart. Check for missing or duplicated notices and correct delivery to the resumed coordinator.

If a check fails, retain the diagnostic and queued notices. Do not restore unsafe terminal injection as an automatic fallback. The live test should use only its disposable task and should not change the user's projects.
