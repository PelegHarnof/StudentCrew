"""Offline checks for tracked documentation, configuration and release hygiene."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import tomllib
from urllib.parse import unquote, urlsplit

REQUIRED = {"README.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md", "LICENSE",
            "third_party/README.md", "third_party/CodexBar-LICENSE",
            "third_party/claude-codex-computer-use-LICENSE"}
PRIVATE_DIRS = {"state", "private", "local", "planning", "research", "archive", ".crew", ".venv"}


def tracked(root):
    result = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=True)
    return set(filter(None, result.stdout.decode("utf-8").split("\0")))


def private_path(name):
    parts = Path(name).parts
    return (any(part in PRIVATE_DIRS for part in parts) or Path(name).name == "agents.local.json"
            or any(part.startswith(".env") and part != ".env.example" for part in parts)
            or name == "docs/PRE_OPEN_SOURCE_IMPROVEMENTS.md")


def prose(text):
    return re.sub(r"(?ms)^\s*(`{3,}|~{3,})[^\n]*\n.*?^\s*\1\s*$", lambda match: "\n" * match[0].count("\n"), text)


def anchors(text):
    found, counts = set(), Counter()
    for heading in re.findall(r"(?m)^#{1,6}\s+(.+?)\s*#*\s*$", prose(text)):
        heading = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", heading)
        heading = re.sub(r"<[^>]+>", "", heading).lower()
        slug = re.sub(r"[^\w -]", "", heading).replace(" ", "-")
        number = counts[slug]; counts[slug] += 1
        found.add(slug + (f"-{number}" if number else ""))
    found.update(re.findall(r'<a\s+(?:id|name)=["\']([^"\']+)', text))
    return found


def check_links(root, files):
    problems, count = [], 0
    root = root.resolve()
    for name in sorted(files):
        if not name.endswith(".md"):
            continue
        source = root / name
        text = prose(source.read_text(encoding="utf-8"))
        for match in re.finditer(r"!?\[[^]\n]*\]\((<[^>]+>|[^\s)]+)(?:\s+\"[^\"]*\")?\)", text):
            target = match[1].strip("<>")
            url = urlsplit(target)
            if url.scheme or url.netloc:
                continue
            count += 1
            destination = (source.parent / unquote(url.path)).resolve() if url.path else source
            line = text[:match.start()].count("\n") + 1
            if not destination.is_relative_to(root):
                problems.append(f"{name}:{line}: link leaves the repository")
                continue
            relative = destination.relative_to(root).as_posix()
            in_tree = relative in files or any(f.startswith(relative.rstrip("/") + "/") for f in files)
            if not destination.exists() or not in_tree:
                problems.append(f"{name}:{line}: missing/untracked link target {target}")
            elif url.fragment and destination.suffix == ".md":
                if unquote(url.fragment) not in anchors(destination.read_text(encoding="utf-8")):
                    problems.append(f"{name}:{line}: missing heading {target}")
    return problems, count


def check(root):
    files = tracked(root)
    problems = [f"Required file missing: {name}" for name in sorted(REQUIRED - files)]
    problems += [f"Private/local material is tracked: {name}" for name in sorted(files) if private_path(name)]
    link_problems, count = check_links(root, files)
    problems.extend(link_problems)
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    version = re.search(r'^__version__ = "([^"]+)"', (root / "src/student_crew/__init__.py").read_text(), re.M)
    if not version or version[1] != project["version"]:
        problems.append("Package and runtime versions disagree")
    if project.get("dependencies"):
        problems.append("Runtime Python dependencies changed; review the documented no-dependency boundary")
    config = json.loads((root / "config/agents.json").read_text(encoding="utf-8"))
    if config.get("wake", {}).get("mode") != "codex-queue":
        problems.append("Default notifications must use the separate Codex queue")
    for name, profile in config["agents"].items():
        if not isinstance(profile.get("kind"), str) or not isinstance(profile.get("args"), list) or not all(isinstance(arg, str) for arg in profile["args"]):
            problems.append(f"Invalid worker profile: {name}")
    for name in sorted(REQUIRED):
        if name.endswith("LICENSE") and name in files and "Permission is hereby granted" not in (root / name).read_text():
            problems.append(f"Expected MIT notice missing from {name}")
    return problems, len(files), count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    try:
        problems, files, links = check(args.root)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        print(f"Repository check failed: {error}")
        return 1
    for problem in problems:
        print(problem)
    print(f"Checked {files} tracked files and {links} local Markdown links: {'FAIL' if problems else 'PASS'}")
    return int(bool(problems))


if __name__ == "__main__":
    raise SystemExit(main())
