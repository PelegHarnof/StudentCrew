# Portability audit — October 22, 2026

StudentCrew has code paths for macOS, Linux, WSL 2, and experimental native Windows. This is not a claim that every OS release, architecture, shell, provider account, or CLI version works.

This is a historical audit. [Current validation](LIVE_RESULTS.md) includes the
later default queued transport, allowance readers, archives and Mac-only native
Computer Use. Native Computer Use is not provided on Linux or Windows.

| Environment | Optional `crew` shortcut | Full workflow evidence |
| --- | --- | --- |
| macOS | Bash / Zsh installer | Previously live-tested on Apple Silicon |
| Linux | Bash / Zsh installer | CI fixtures; no real agent run |
| Windows via WSL 2 | Bash / Zsh installer inside WSL with Linux tools | No real agent run; not separately in CI |
| Native Windows | PowerShell 5.1 / 7 installer; install per edition | Experimental; CI fixtures, no real agent run |

The shortcut is shell-specific. Fish and cmd.exe do not receive this shortcut automatically. Existing `.cmd` entrypoints still provide native Windows CLI access. Setup documents architecture restrictions, including Kiro's x64-only Windows installer and vendor install limitations on Linux musl. WSL 1 is rejected.

## Audit and changes

Two independent local reviews inspected runtime portability and setup/platform planning. Windows locking, process liveness, filesystem retries, worker shell quoting, and watcher environment transfer already have explicit Windows handling.

- Added PowerShell shortcut installation and launching, including checkout paths containing spaces, apostrophes, and Unicode.
- Preserved existing profile contents and backed up original bytes before converting supported profile encodings to UTF-8 with BOM. Conflicting definitions in the edited profile stop installation.
- Fixed `codex-queue` lookup for npm installations: run the JavaScript entrypoint through Node, avoiding batch interpretation of notification text. Nonstandard batch wrappers require native Codex or a standard npm install. Queued delivery is now the default; undelivered messages remain queued on error, without a terminal-typing fallback.
- Corrected native Windows follow-up instructions and clarified Herdr's Windows installation paths against its [official installer](https://herdr.dev/install.ps1).
- Extended CI syntax checks and added shell integration, encoding, platform constraint, and Windows npm notification regression checks.

## Local validation

Python 3.13 on macOS: **30 passed, 3 skipped**. The skips are the native Windows npm execution check and two Windows PowerShell 5.1 cases; PowerShell 7, Bash, and Zsh checks ran locally. Tests use temporary profiles and fake Herdr functions/executables; no real Herdr sessions or agents start. Existing workflow fixtures use temporary Git repositories.

The GitHub Actions matrix runs Ubuntu, macOS, and Windows with Python 3.11 and 3.13. **All six jobs passed on commit `70d834e`**, including native Windows shortcut and npm notification checks: [verified CI run](https://github.com/PelegHarnof/StudentCrew/actions/runs/39886569645). The earlier shortcut fixture omitted runtime sources; that fixture was corrected before this successful run.

The independent reviews' blocking findings were fixed and the fixes approved. The implementation and corrected fixtures were pushed to `main`; the repository remains private. Passing fixtures still leave clean-machine installation, real CLI authentication, worker startup, permissions, and end-to-end agent notifications unverified on Linux, WSL, and native Windows. Existing live evidence is in [LIVE_RESULTS.md](LIVE_RESULTS.md).
