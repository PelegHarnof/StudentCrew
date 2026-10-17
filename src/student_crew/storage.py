from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time

from .errors import CrewError


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def file_digest(path):
    hasher = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def harness_fingerprint():
    folder = Path(__file__).resolve().parent
    return digest({path.name: file_digest(path) for path in sorted(folder.glob("*.py"))})


def private_dir(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_symlink():
        raise CrewError(f"Private directory cannot be a symlink: {path}")
    path.chmod(0o700)
    return path


def write_json(path, value):
    path = Path(path)
    private_dir(path.parent)
    fd, temporary = tempfile.mkstemp(prefix=".crew-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(value, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


@contextmanager
def file_lock(path):
    path = Path(path)
    private_dir(path.parent)
    with path.open("a+") as stream:
        os.chmod(path, 0o600)
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise CrewError("This run already has an active operation") from error
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


class RunStore:
    def __init__(self, path):
        self.path = Path(path).resolve()
        if not (self.path / "run.json").is_file():
            raise CrewError(f"Not a crew run: {self.path}")

    @classmethod
    def create(cls, path, manifest):
        path = Path(path)
        if path.exists():
            raise CrewError("Run already exists")
        private_dir(path)
        write_json(path / "run.json", manifest)
        store = cls(path)
        store.append("run.prepared", {"mode": manifest["mode"], "spec_hash": manifest["spec_hash"]})
        return store

    def load(self):
        return json.loads((self.path / "run.json").read_text())

    def save(self, value):
        write_json(self.path / "run.json", value)

    def lock(self):
        return file_lock(self.path / ".operation.lock")

    def events(self):
        path = self.path / "events.jsonl"
        if not path.exists():
            return []
        try:
            rows = [json.loads(line) for line in path.read_text().splitlines()]
        except (ValueError, UnicodeError) as error:
            raise CrewError("Event log is damaged") from error
        previous = None
        for index, row in enumerate(rows, 1):
            body = {key: value for key, value in row.items() if key != "hash"}
            if row.get("seq") != index or row.get("previous_hash") != previous or digest(body) != row.get("hash"):
                raise CrewError("Event log integrity check failed")
            previous = row["hash"]
        return rows

    def append(self, event, data=None):
        with file_lock(self.path / ".events.lock"):
            rows = self.events()
            body = {
                "seq": len(rows) + 1, "at": utc_now(), "monotonic_ns": time.monotonic_ns(),
                "event": event, "data": data or {},
                "previous_hash": rows[-1]["hash"] if rows else None,
            }
            row = {**body, "hash": digest(body)}
            path = self.path / "events.jsonl"
            with path.open("a") as stream:
                os.chmod(path, 0o600)
                stream.write(canonical(row) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
            return row

    def artifact(self, name, text):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
            raise CrewError("Invalid artifact name")
        folder = private_dir(self.path / "artifacts")
        path = folder / name
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w") as stream:
            stream.write(text)
        return {"file": str(path), "sha256": file_digest(path)}
