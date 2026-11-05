# Optional crew shortcut

## macOS, Linux and WSL 2

With Zsh or Bash, install one alias from your StudentCrew checkout:

```sh
./bin/install-alias
```

The installer adds `crew` to your shell configuration and prints the `source` command to activate it in your current terminal. Run that command, or open a new terminal. Use `./bin/install-alias --shell zsh` or `--shell bash` if your login shell differs from the one you use. Bash users whose login profile does not load `~/.bashrc` must source that file there. Normal setup never installs this shortcut.

## Native Windows

From PowerShell in the checkout, run:

```powershell
.\bin\install-alias.ps1
```

Run the printed activation command, or open a new PowerShell window. This installs a function named `crew` in your current user's all-hosts PowerShell profile. It preserves an existing profile as `<profile>.studentcrew.bak` and saves the updated profile as UTF-8 with BOM for Windows PowerShell compatibility. UTF-8 and BOM-marked UTF-16 profiles are accepted; convert other encodings first. Windows PowerShell 5.1 and PowerShell 7 use separate profiles; install it in each edition you use. If script execution is disabled, enable local scripts according to your machine's policy; managed machines may require administrator help. The shortcut supports PowerShell; cmd.exe, Fish and other shells need their own shell configuration. WSL users should use the Bash/Zsh installer inside WSL, with Linux copies of the tools.

## Launch behavior

Then, from any directory:

```sh
crew
```

- **Outside Herdr:** opens or attaches to a dedicated persistent Herdr session named `studentcrew`. A new session starts from the StudentCrew checkout. In its shell, run `crew` again to start the Codex coordinator.
- **In a Herdr shell:** starts the coordinator in the StudentCrew checkout automatically. Type your request once Codex opens.
- **With arguments**, such as `crew status` or `crew doctor`: runs the existing StudentCrew CLI. It does not open a session; commands that need Herdr still require a Herdr pane.

An existing session resumes its tabs and running agents; attaching does not reset their directories or start a second coordinator. If Codex is already open, continue that conversation. Run `crew` only at a shell prompt, not in an agent's chat input. Keep the checkout at its installed path. To uninstall, remove the StudentCrew comment and `alias crew=...` line from `~/.zshrc` (or `$ZDOTDIR/.zshrc`) or `~/.bashrc`, then run `unalias crew` in the current shell. On PowerShell, remove the comment and `function global:crew ...` line from the profile printed during installation, then run `Remove-Item Function:\crew`. The installers refuse to replace a `crew` definition they recognize in that profile; also check for conflicting definitions in other loaded profiles.
