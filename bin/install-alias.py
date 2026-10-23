"""Install the optional crew alias for Bash or Zsh, preserving existing config."""
import argparse
import os
from pathlib import Path
import re
import shlex


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shell", choices=("bash", "zsh"),
                        default=Path(os.environ.get("SHELL", "")).name)
    args = parser.parse_args()
    if args.shell not in ("bash", "zsh"):
        parser.error("choose --shell bash or --shell zsh")
    profile = (Path(os.environ.get("ZDOTDIR") or Path.home()) / ".zshrc"
               if args.shell == "zsh" else Path.home() / ".bashrc")
    # Quote twice: once for the executable path, once for the alias value.
    launch = Path(__file__).resolve().with_name("launch")
    line = "alias crew=" + shlex.quote(shlex.quote(str(launch)))
    existing = profile.read_text() if profile.exists() else ""
    if line in existing.splitlines():
        print(f"crew is already configured in {profile}")
    else:
        if re.search(r"(?m)^\s*(?:alias\s+crew=|function\s+crew(?:\s|\(|\{|$)|crew\s*\(\))", existing):
            parser.error(f"{profile} already defines crew; remove or rename that definition first")
        profile.parent.mkdir(parents=True, exist_ok=True)
        with profile.open("a") as handle:
            handle.write("\n# StudentCrew optional shortcut (remove these two lines to uninstall)\n" + line + "\n")
        print(f"Added crew to {profile}")
    print(f"Run: source {shlex.quote(str(profile))}")
    print("Then run crew from any directory. Keep this checkout at its current path.")


if __name__ == "__main__":
    main()
