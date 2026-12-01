# Setup

`bin/setup` checks the tools StudentCrew needs and, only when you ask, installs the missing ones from their official sources. It reuses any working tool, no matter what installed it (npm, Homebrew, a vendor installer, your distribution). It never upgrades, reinstalls or replaces an existing tool. The detect → plan → consent flow follows [firstmate's bootstrap](https://github.com/kunchenguid/firstmate/blob/83b70ef49e33eff529f574618415997c8ef67518/bin/fm-bootstrap.sh); firstmate itself targets macOS and Linux.

## Get the checkout

You need the repository files first. Clone them with Git (`git clone https://github.com/PelegHarnof/StudentCrew.git`), or on macOS/Linux download and unpack a source archive if Git is not installed yet. Native Windows should use a Git clone so `.gitattributes` supplies the CRLF line endings required by the batch launchers. A script inside the checkout cannot install the Git you need to clone it. StudentCrew runs from this checkout; a standalone wheel is not supported.

## Commands

| Platform | Check (changes nothing) | Install what is missing |
| --- | --- | --- |
| macOS, Linux, WSL 2 | `./bin/setup` | `./bin/setup --install` |
| Native Windows (experimental) | `bin\setup.cmd` (or `bin\setup.ps1`) | `bin\setup.cmd --install` |

- **Default:** local inspection and a plan. No downloads, installs, settings or profile writes, sign-in or model requests. It does not start Herdr, and on macOS it never runs Apple's `/usr/bin/git` or `/usr/bin/python3` stubs, which would open the Command Line Tools installer.
- **`--install`:** shows the exact commands, sources and effects and asks before installing. On macOS, Linux and WSL, missing Python is a separate first step with its own confirmation. Setup rechecks with a refreshed PATH. It reports what installed, what failed, and what is still manual. Completed installs are kept, so you can fix a failure and run it again.
- **`--install --yes`:** accepts the shown plan without asking. `--yes` on its own is refused; it never turns a check into an install. Neither flag skips your OS password, a Windows administrator prompt or a vendor sign-in.

The entry points work before Python is installed. They choose a Python 3.11 or newer the same way every launcher does (`bin/_python.sh`, `bin\_python.cmd`): `CREW_PYTHON` if set, then `python3`, `python3.14` … `python3.11`, then `python`. On Windows the order is the `py` launcher, then `python.exe`. A `python3` that is too old is skipped instead of hiding a newer versioned one. `bin/crew`, `bin/live-check` and the watcher all use the interpreter selected this way. The Microsoft Store `python.exe` aliases are never run.

## What it checks

| Tool | Found as | Compatibility check (help text only) |
| --- | --- | --- |
| Python ≥ 3.11 | see above | version |
| Git | `git` | `rev-parse --path-format=absolute` ([Git 2.31](https://github.com/git/git/blob/master/Documentation/RelNotes/2.31.0.adoc); `--end-of-options` came in [2.30](https://github.com/git/git/blob/master/Documentation/RelNotes/2.30.0.adoc)) |
| Herdr | `herdr` | `agent start --kind` lists the configured agent kinds. `tab create` has `--cwd --label --no-focus --env`. Cleanup uses `pane process-info --pane`. |
| Codex CLI | `codex` | `--remote`, `--remote-auth-token-env`; `app-server --listen --ws-auth --ws-token-file`; `queue --thread --message --remote --remote-auth-token-env` for queued updates |
| Kiro CLI 3 | `kiro-cli` | major version and the configured flags in `kiro-cli chat --help` |
| Antigravity CLI | `agy` | configured flags, including `--mode` for the packaged `agy` profile. Auto needs a supported CLI version, account and sandbox. See [model and permission settings](CONFIGURATION.md). |

Each tool is reported as `ok`, `missing`, `broken` (found but does not run), `incompatible` (lacks a required option), `not-on-path` (installed in the vendor's default folder, which is not on PATH), `windows-binary` (WSL found the Windows copy) or `apple-stub`. Extra copies later on PATH are listed. Setup never overwrites a broken or incompatible tool; it tells you which copy is in the way and, when the path makes it obvious (inside `node_modules` or Homebrew's Cellar), which installer to update it with. Otherwise the owner is reported as unknown. Homebrew is optional and its absence is not an error.

Setup does not check sign-in, account or model access, the Herdr server and socket, or the full crew workflow. `crew doctor` does not either. After setup, sign in to each agent yourself (`codex` once, `kiro-cli login`, `agy` once in a browser), then run `./bin/live-check` from a plain Herdr shell. It sends AGY a small test prompt. The optional `--kiro` check uses the configured Kiro profile and consumes Kiro credits. [Kiro worker permissions](CONFIGURATION.md#kiro-worker-permissions).

On native Windows, use `bin\live-check.cmd` instead. The optional `crew` shortcut has separate Bash/Zsh and PowerShell installers; see the [shortcut guide](SHORTCUT.md).

## Optional native Mac testing

The basic crew does not require Computer Use. For native app QA, separately
install/enable the OpenAI desktop Computer Use runtime and its signed launcher,
then run `./bin/crew computer doctor`. Setup does not install that proprietary
runtime or grant OS privacy permissions. [Computer Use](COMPUTER_USE.md) explains
its prerequisites, experimental status and Xcode Device Hub support.

Kiro/AGY usage checks are built in. They reuse the installed CLIs and existing
login state; no CodexBar app or new tracking service is required. See
[quota readers](QUOTAS.md).

## Installation sources

| Missing | macOS | Linux / WSL 2 | Native Windows |
| --- | --- | --- | --- |
| Python | existing Homebrew: `brew install python@3.13`; otherwise manual, [python.org](https://www.python.org/downloads/macos/) | distribution packages found in the local index (`apt-get`, `dnf`; `pacman` installs `python`); otherwise manual | manual, [python.org](https://www.python.org/downloads/windows/) |
| Git | existing Homebrew: `brew install git`; otherwise `xcode-select --install` (Apple's dialog) | `apt-get`, `dnf`, `pacman`, `zypper` or `apk` per [git-scm.com](https://git-scm.com/install/linux) | manual, [Git for Windows](https://git-scm.com/install/windows) |
| Herdr | [install.sh](https://herdr.dev/docs/install/) | install.sh | [install.ps1](https://herdr.dev/docs/windows-beta/) |
| Codex CLI | [install.sh](https://developers.openai.com/codex/cli) | install.sh | install.ps1 |
| Kiro CLI | [install](https://kiro.dev/docs/cli/) (bash) | install (bash; needs `unzip`) | install.ps1 (x64 MSI only) |
| Antigravity CLI | [install.sh](https://antigravity.google/product/antigravity-cli/) (bash) | install.sh (bash) | install.ps1 |

Vendor scripts are downloaded over HTTPS with `curl` (20 s to connect, 300 s limit) to a temporary file and run unmodified with the shell they declare. The vendors control the current installer versions and their verification steps. On Windows they run as `powershell -NoProfile -ExecutionPolicy Bypass -Command "irm … | iex"`, the vendors' documented form; the policy bypass applies to that one process only. An installer that runs longer than `CREW_SETUP_INSTALL_TIMEOUT` seconds (default 1800) is stopped and reported as failed. Setup adds no third-party package repositories, does not install Homebrew, does not replace the system Python and does not enable WSL. On Linux, vendor installers are run only on x86_64/arm64 with glibc; other C libraries (for example Alpine's musl) and architectures get manual instructions. Use `winget` or Chocolatey yourself if you prefer; git-scm.com notes that those Git packages are not maintained by Git for Windows.

## Platform status

| Environment | What exists | Verified |
| --- | --- | --- |
| macOS | POSIX setup and launchers | Full crew workflow live-tested (Apple Silicon). Setup was exercised there with isolated fake tools and installers only; no clean-machine install yet |
| Linux | Same POSIX setup | CI fixture tests (Ubuntu). No real agent workflow on Linux yet |
| Windows via WSL 2 | The Linux route | Not run end to end yet |
| Native Windows | `bin\*.cmd` launchers, `bin\setup.ps1`, Windows file locking and process checks | CI fixture tests and launcher smoke checks only. Experimental |

The CI matrix (macOS, Ubuntu and Windows on Python 3.11 and 3.13) runs fixture tests with a fake Herdr. It does not show that a real installed stack or a live agent works on those systems. Details: [LIVE_RESULTS.md](LIVE_RESULTS.md).

### WSL 2

Use WSL 2; WSL 1 is refused. Clone the repository in your Linux home (`~/…`), not under `/mnt/c`, and run `./bin/setup` inside WSL. WSL puts Windows programs on PATH by default; setup reports a Windows `codex.exe` (or any tool under `/mnt/<drive>/`) as `windows-binary` and plans the Linux build instead of reusing it. Run Herdr and the agents inside WSL too.

### Native Windows (experimental)

Herdr documents native Windows as [generally available with limitations](https://herdr.dev/docs/windows-beta/). Kiro CLI's Windows installer provides only an x64 MSI, Kiro documents Windows 11 with PowerShell, and Kiro is not in Herdr's Windows integration-install list (Herdr tracks Kiro's state without an integration). Nobody has run the full StudentCrew workflow on native Windows yet. What StudentCrew changes there:

- `bin\coordinator.cmd`, `bin\crew.cmd`, `bin\live-check.cmd` and `bin\setup.cmd` replace the POSIX scripts.
- The watcher tab starts in `bin\` and runs `.\crew-watch.cmd`, a command that is valid in PowerShell and cmd.exe. The interpreter and coordinator pane are passed as `herdr tab create --env` values, never as typed text.
- Watcher liveness uses a read-only `OpenProcess`/`GetExitCodeProcess` query. `os.kill(pid, 0)` would terminate the process on Windows.
- AGY settings updates lock one byte of `settings.json.lock` with `msvcrt`, waiting at most 30 s. Windows has no 0600 mode, so AGY trust backups go to `%LOCALAPPDATA%\StudentCrew\private\` and rely on that profile folder's default per-user ACL. StudentCrew sets no ACLs itself. See [AGY_TRUST.md](AGY_TRUST.md).

If something there does not work, use WSL 2.

## Fixture variables

Setup's own evidence runs use `CREW_SETUP_PLATFORM`, `CREW_SETUP_ARCH`, `CREW_SETUP_LIBC`, `CREW_SETUP_OS_RELEASE`, `CREW_SETUP_KERNEL_RELEASE` and `CREW_SETUP_VENDOR_DIRS` to simulate other systems with fake tools. They are for testing only and do not make an unsupported system supported.
