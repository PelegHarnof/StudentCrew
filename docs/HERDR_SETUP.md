# Herdr communication setup

Herdr owns the terminals and delivers prompts through its native `agent` commands. Its skill is an instruction file teaching an agent how to use that surface. A worker can receive a task and return its response without installing a separate messaging plugin. See the [official skill guide](https://herdr.dev/docs/agent-skill/) and [agent automation reference](https://herdr.dev/docs/agent-automation/).

StudentCrew includes an explicit instruction in every dispatched role to load `herdr --skill` once if it is not already in context. This reads the release-matched skill from the installed binary, including when workers run in isolated application worktrees. It avoids relying on skills installed only in the StudentCrew source checkout. Actual worker execution of these instructions remains part of the live smoke test.

| Client | Role | Communication behavior |
| --- | --- | --- |
| Codex | Coordinator | Reads the native skill, checks inherited pane context, and routes tasks through the crew harness and Herdr. New coordinators use `--no-daemon`. |
| Kiro | Builder | Receives a bounded task in its own conversation and reports there. It does not control peers. |
| AGY / Gemini | Scout or reviewer | Receives a bounded task and reports there. It does not control peers; source editing is prohibited by its role. |

The skill does not grant filesystem access, change tool approval rules, or prove that plan mode prevents writes. Normal provider permissions and the live refusal probes still apply.

## Continue the existing conversation

From a terminal shell inside Herdr, run:

```sh
./bin/crew resume-in-herdr
```

This installation has a Git-ignored `private/development/herdr-resume.json` containing the existing conversation UUID. On another installation, supply `--session EXISTING_CONVERSATION_UUID`. The command checks the inherited `HERDR_ENV=1` and `HERDR_PANE_ID`, requires an interactive terminal, records the launch attempt privately, and replaces itself with `codex resume --no-daemon`. Its initial prompt requests continuation from `docs/NEXT_SESSION.md`; a second manual prompt is unnecessary.

`--no-daemon` is confirmed by the installed Codex CLI help. It avoids the shared background server. A shared server is a possible explanation for missing context, not a diagnosed cause; the resumed agent must check its own command environment again.

Launching from the desktop assistant's current environment fails before starting Codex or contacting Herdr, because neither context variable is present. Opening the Herdr UI elsewhere does not give this process inherited pane context. Do not synthesize variables, copy another pane's context, or drive another client's focused terminal to bypass this boundary.

## Optional native skill discovery and integrations

A native skill installation can improve discovery when using these CLIs independently of StudentCrew. It is optional for the explicit `herdr --skill` loading above. Kiro supports workspace `.kiro/skills/` and global `~/.kiro/skills/`; a custom agent may need a `skill://` entry in its resources. See [Kiro's skill documentation](https://kiro.dev/docs/skills/). Installed AGY documentation identifies `.agents/skills/` and `~/.gemini/config/skills/` as discovery locations.

Herdr's session integrations are separate from the skill. The installed Herdr 0.9.3 help offers `codex` and `antigravity-cli` integration installers, with no Kiro installer. Integrations support native session identity/restore; their presence alone does not establish working task routing or token telemetry. Inspect supported installed integration metadata during live setup before changing any provider configuration. See [Herdr's integration reference](https://herdr.dev/docs/integrations/). Current website docs may describe a newer release; installed CLI help and `herdr --skill` determine local syntax.

No global provider files or native integration hooks were changed by this setup. Live account checks, task execution, permission probes, and telemetry verification are still pending.
