"""Check source/wheel contents against tracked files; never upload artifacts."""
from __future__ import annotations

import argparse
import configparser
from pathlib import Path, PurePosixPath
import tarfile
import zipfile

from check_repo import private_path, tracked

NOTICES = {"LICENSE", "third_party/CodexBar-LICENSE", "third_party/claude-codex-computer-use-LICENSE"}
SOURCE_RUNTIME = {
    "AGENTS.md", "MISSION.md", "README.md", "docs/COORDINATOR.md",
    ".agents/skills/summary/SKILL.md", ".agents/skills/summary/agents/openai.yaml",
}
RUNTIME_DIRS = ("bin/", "config/", "prompts/", "src/student_crew/")


def check_names(names, files, *, wheel=False):
    problems = []
    if wheel:
        notices = {name.split(".dist-info/licenses/", 1)[1] for name in names if ".dist-info/licenses/" in name}
        modules = {name.removeprefix("src/") for name in files if name.startswith("src/student_crew/")}
        problems += [f"Wheel lacks runtime input: {name}" for name in sorted(modules - names)]
        for name in names:
            if ".dist-info/" in name:
                tail = name.split(".dist-info/", 1)[1]
                if tail not in {"METADATA", "WHEEL", "entry_points.txt", "top_level.txt", "RECORD"} | {"licenses/" + n for n in NOTICES}:
                    problems.append(f"Unexpected wheel metadata: {name}")
            elif "src/" + name not in files:
                problems.append(f"Untracked wheel content: {name}")
    else:
        notices = set(names)
        expected = SOURCE_RUNTIME | {name for name in files if name.startswith(RUNTIME_DIRS)}
        for name in sorted(expected - names):
            problems.append(f"Source archive lacks runtime input: {name}")
        for name in names:
            metadata = name in ("PKG-INFO", "setup.cfg") or (name.startswith("src/student_crew.egg-info/")
                and Path(name).name in {"PKG-INFO", "SOURCES.txt", "dependency_links.txt", "entry_points.txt", "requires.txt", "top_level.txt"})
            if name not in files and not metadata:
                problems.append(f"Untracked source content: {name}")
    for name in names:
        if private_path(name) or ".." in PurePosixPath(name).parts or PurePosixPath(name).is_absolute():
            problems.append(f"Private/unsafe artifact path: {name}")
    problems += [f"Upstream/project license missing: {notice}" for notice in NOTICES - notices]
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    files = tracked(Path(__file__).resolve().parents[1])
    root = Path(__file__).resolve().parents[1]
    wheels, sources = list(args.directory.glob("*.whl")), list(args.directory.glob("*.tar.gz"))
    problems = []
    if not wheels or not sources:
        problems.append("Build both wheel and source archive before checking artifacts")
    for path in wheels:
        with zipfile.ZipFile(path) as archive:
            names = {name for name in archive.namelist() if not name.endswith("/")}
            for name in names:
                if ".dist-info/licenses/" in name:
                    notice = name.split(".dist-info/licenses/", 1)[1]
                    if notice in NOTICES and archive.read(name) != (root / notice).read_bytes():
                        problems.append(f"{path.name}: changed license notice {notice}")
        problems += [f"{path.name}: {problem}" for problem in check_names(names, files, wheel=True)]
    for path in sources:
        with tarfile.open(path) as archive:
            members = [member for member in archive.getmembers() if not member.isdir()]
            names = {member.name.split("/", 1)[-1] for member in members}
            if any(not member.isfile() for member in members):
                problems.append(f"{path.name}: archive contains linked or special files")
            for member in members:
                parts = PurePosixPath(member.name).parts
                if not parts or parts[0] != path.name.removesuffix(".tar.gz") or ".." in parts or "\\" in member.name:
                    problems.append(f"{path.name}: unsafe source archive root/path")
                if not member.isfile():
                    continue
                relative = member.name.split("/", 1)[-1]
                if relative in NOTICES and archive.extractfile(member).read() != (root / relative).read_bytes():
                    problems.append(f"{path.name}: changed license notice {relative}")
                if relative == "setup.cfg" and relative not in files:
                    metadata = configparser.ConfigParser()
                    metadata.read_string(archive.extractfile(member).read().decode("utf-8"))
                    if metadata.sections() != ["egg_info"] or dict(metadata["egg_info"]) != {"tag_build": "", "tag_date": "0"}:
                        problems.append(f"{path.name}: unexpected generated setup.cfg")
        problems += [f"{path.name}: {problem}" for problem in check_names(names, files)]
    for problem in problems:
        print(problem)
    print(f"Artifact contents and license notices: {'FAIL' if problems else 'PASS'}")
    return int(bool(problems))


if __name__ == "__main__":
    raise SystemExit(main())
