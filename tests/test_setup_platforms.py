"""Platform planning constraints; no installer or agent is executed."""
from student_crew import setup


def test_wsl_versions():
    assert "WSL 1" in setup.unsupported_reason(setup.Platform("wsl", "x86_64", wsl=1))
    assert setup.unsupported_reason(setup.Platform("wsl", "x86_64", wsl=2)) is None


def test_vendor_architecture_and_libc_limits():
    action = setup.vendor_action("kiro", "Kiro", setup.Platform("windows", "arm64"))
    assert "x64" in action.manual
    assert not action.argv
    action = setup.vendor_action("kiro", "Kiro", setup.Platform("linux", "x86_64", libc="musl"))
    assert action.manual
    assert not action.argv


def test_windows_setup_instructions(capsys):
    setup.print_limits(setup.Platform("windows", "x86_64"))
    assert r"bin\live-check.cmd" in capsys.readouterr().out
