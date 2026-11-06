"""Bounded text preservation before worktree cleanup. Never auto-prunes."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import time


class ArchiveError(ValueError):
    pass


def usage(root):
    return sum(path.stat().st_size for path in Path(root).rglob("*") if path.is_file() and not path.is_symlink())


def preserve(tasks, root, *, max_bytes=128 * 1024 * 1024, max_file_bytes=256 * 1024, check_only=False):
    """Check capacity under the mutation lock and optionally write the snapshot."""
    root = Path(root)
    pending, saved = {}, {}
    for task in tasks:
        old = task.get("archive")
        if old and Path(old, "manifest.json").is_file() and not Path(task["worktree"]).is_dir():
            saved[task["id"]] = old
            continue
        crew_dir = Path(task["worktree"]) / ".crew"
        files = {}
        for suffix in ("brief.md", "report.md"):
            source = crew_dir / f"{task['id']}.{suffix}"
            if source.is_symlink() or crew_dir.is_symlink():
                raise ArchiveError(f"Refusing linked archive source {source}; worktree kept")
            if not source.exists():
                continue
            if not source.is_file():
                raise ArchiveError(f"{source.name} is not a regular file; worktree kept")
            if source.stat().st_size > max_file_bytes:
                raise ArchiveError(f"{source.name} exceeds archive per-file limit; worktree kept")
            with source.open("rb") as handle:
                data = handle.read(max_file_bytes + 1)
            if len(data) > max_file_bytes or b"\x00" in data:
                raise ArchiveError(f"{source.name} is oversized or binary; worktree kept")
            try:
                data.decode("utf-8")
            except UnicodeDecodeError:
                raise ArchiveError(f"{source.name} is not UTF-8 text; worktree kept") from None
            files[source.name] = data
        manifest = {"id": task["id"], "created_at": time.time(), "branch": task["branch"],
                    "files": {name: {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                              for name, data in files.items()},
                    "missing": [suffix for suffix in ("brief.md", "report.md") if f"{task['id']}.{suffix}" not in files],
                    "scope": "brief and report only; evidence and other ignored files are not archived"}
        encoded = json.dumps(manifest, indent=2).encode() + b"\n"
        files["manifest.json"] = encoded
        pending[task["id"]] = files
    if usage(root) + sum(len(data) for files in pending.values() for data in files.values()) > max_bytes:
        raise ArchiveError("Archive budget reached; cleanup cancelled and worktree kept. Move archives to another disk or raise archive.max_bytes.")
    if check_only:
        return saved
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    for tid, files in pending.items():
        temporary = Path(tempfile.mkdtemp(prefix=f".{tid}-", dir=root))
        try:
            for name, data in files.items():
                with (temporary / name).open("xb") as handle:
                    os.chmod(temporary / name, 0o600)
                    handle.write(data)
            # Each snapshot is immutable. A repeated cleanup after a failure
            # cannot overwrite the earlier report.
            destination = root / temporary.name.lstrip(".")
            temporary.rename(destination)
            saved[tid] = str(destination.resolve())
        finally:
            if temporary.exists():
                shutil.rmtree(temporary)
    return saved
