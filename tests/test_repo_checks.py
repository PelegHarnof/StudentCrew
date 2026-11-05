"""Fault-injection checks for documentation and release-content gates."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import check_artifacts
import check_repo


def test_links_check_headings_and_reject_untracked_private_targets(tmp_path):
    (tmp_path / "README.md").write_text("# Read me\n\n[Guide](guide.md#same-heading-1)\n[Private](private.md)\n[Gone](guide.md#missing)\n")
    (tmp_path / "guide.md").write_text("# Same heading\n\n## Same heading\n")
    (tmp_path / "private.md").write_text("local only")
    problems, count = check_repo.check_links(tmp_path, {"README.md", "guide.md"})
    assert count == 3 and len(problems) == 2
    assert any("private.md" in problem for problem in problems)
    assert any("#missing" in problem for problem in problems)


def test_markdown_examples_are_not_real_links(tmp_path):
    (tmp_path / "README.md").write_text("# Guide\n\n```md\n[Example](missing.md)\n```\n\n[Top](#guide)\n")
    assert check_repo.check_links(tmp_path, {"README.md"}) == ([], 1)


def test_source_archive_refuses_private_data_and_missing_runtime():
    names = check_artifacts.SOURCE_RUNTIME | check_artifacts.NOTICES
    assert check_artifacts.check_names(names, names) == []
    assert any("Private/unsafe" in message for message in check_artifacts.check_names(names | {"config/agents.local.json"}, names))
    assert any("lacks runtime" in message for message in check_artifacts.check_names(names - {"bin/crew"}, names))


def test_wheel_requires_all_notices_and_only_tracked_modules():
    prefix = "student_crew-0.2.0.dist-info/licenses/"
    names = {prefix + notice for notice in check_artifacts.NOTICES} | {"student_crew/crew.py"}
    files = {"src/student_crew/crew.py"}
    assert check_artifacts.check_names(names, files, wheel=True) == []
    assert check_artifacts.check_names(names - {prefix + "third_party/CodexBar-LICENSE"}, files, wheel=True)
    assert check_artifacts.check_names(names | {"personal.py"}, files, wheel=True)
