# Platform notes

| Environment | Shell shortcut | Runtime |
| --- | --- | --- |
| macOS | Bash or Zsh | POSIX launcher; live workflow coverage on Apple Silicon |
| Linux | Bash or Zsh | POSIX launcher; Ubuntu fixture coverage |
| Windows via WSL 2 | Bash or Zsh inside WSL | Use the Linux tools inside WSL |
| Native Windows | PowerShell 5.1 or 7 | Batch launchers and automated fixtures; experimental |

The shell shortcut supports Bash, Zsh, and PowerShell. Use the
[standard launcher](SETUP.md) in other shells. See the
[setup guide](SETUP.md#installation-sources) for installer architecture and platform
requirements and the [validation guide](LIVE_RESULTS.md) for test coverage.
