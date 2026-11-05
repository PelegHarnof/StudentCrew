from pathlib import Path

import pytest

from student_crew import archive


def task(tmp_path):
    directory = tmp_path / "worktree/.crew"
    directory.mkdir(parents=True)
    (directory / "demo.report.md").write_text("Summary: original\n")
    (directory / "large-video.mov").write_bytes(b"x" * 100_000)
    return {"id": "demo", "branch": "crew/demo", "worktree": str(directory.parent)}


def test_preserve_is_text_only_bounded_and_immutable(tmp_path):
    row = task(tmp_path)
    root = tmp_path / "archives"
    saved = archive.preserve([row], root, max_bytes=5000)
    path = Path(saved["demo"])
    assert (path / "demo.report.md").read_text() == "Summary: original\n"
    assert not (path / "large-video.mov").exists()
    assert archive.usage(root) < 5000
    (Path(row["worktree"]) / ".crew/demo.report.md").write_text("Summary: newer\n")
    new = archive.preserve([row], root)
    assert new["demo"] != saved["demo"]
    assert (path / "demo.report.md").read_text() == "Summary: original\n"


def test_oversized_and_linked_sources_stop_preservation(tmp_path):
    row = task(tmp_path)
    root = tmp_path / "archives"
    with pytest.raises(archive.ArchiveError, match="per-file"):
        archive.preserve([row], root, max_file_bytes=2)
    source = Path(row["worktree"]) / ".crew/demo.report.md"
    source.unlink()
    try:
        source.symlink_to(tmp_path / "private-data")
    except OSError:
        pytest.skip("Symlink creation unavailable")
    with pytest.raises(archive.ArchiveError, match="linked"):
        archive.preserve([row], root)
