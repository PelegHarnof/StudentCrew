"""Shell integration checks without starting Herdr, agents, or touching user profiles."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(os.name == "nt", reason="POSIX shells")
@pytest.mark.parametrize("shell", ["bash", "zsh"])
def test_posix_shortcut(tmp_path, shell):
    executable = shutil.which(shell)
    if not executable:
        pytest.skip(f"{shell} unavailable")
    checkout = tmp_path / "Student Crew's checkout"
    shutil.copytree(ROOT / "bin", checkout / "bin")
    profile = tmp_path / (".zshrc" if shell == "zsh" else ".bashrc")
    profile.write_text("# keep existing settings\n")
    tools = tmp_path / "tools"
    tools.mkdir()
    fake = tools / "herdr"
    fake.write_text('#!/bin/sh\nprintf "%s\\n" "$PWD" "$@"\n')
    fake.chmod(0o755)
    env = dict(os.environ, HOME=str(tmp_path), SHELL=executable,
               CREW_PYTHON=sys.executable, PATH=str(tools) + os.pathsep + os.environ["PATH"])
    for key in ("ZDOTDIR", "HERDR_ENV", "HERDR_PANE_ID"):
        env.pop(key, None)
    def install():
        return subprocess.run([str(checkout / "bin/install-alias")], env=env,
                              capture_output=True, text=True)
    assert install().returncode == 0
    first = profile.read_bytes()
    assert install().returncode == 0
    assert profile.read_bytes() == first
    assert first.startswith(b"# keep existing settings\n")
    script = 'source "$1"\neval crew\n'
    if shell == "bash":
        script = 'shopt -s expand_aliases\n' + script
    result = subprocess.run([executable, "-f", "-c", script, "check", str(profile)],
                            env=env, cwd=tools, capture_output=True, text=True, check=True)
    assert f"{checkout}\n--session\nstudentcrew" in result.stdout
    for conflict in ("alias crew=other\n", "function crew { echo other; }\n", "crew() { echo other; }\n"):
        profile.write_text(conflict)
        assert install().returncode != 0
        assert profile.read_text() == conflict


@pytest.mark.parametrize("ps_name", ["pwsh", "powershell"])
@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
def test_powershell_shortcut(tmp_path, ps_name, encoding):
    ps = shutil.which(ps_name)
    if not ps:
        pytest.skip("PowerShell unavailable")
    checkout = tmp_path / "Student Crew's café checkout"
    shutil.copytree(ROOT / "bin", checkout / "bin")
    shutil.copytree(ROOT / "src", checkout / "src")
    profile = tmp_path / "profile.ps1"
    profile.write_text("# keep existing settings\n", encoding=encoding)
    original = profile.read_bytes()
    env = dict(os.environ, CREW_PYTHON=sys.executable)
    env.pop("HERDR_ENV", None)
    def install():
        return subprocess.run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                               str(checkout / "bin/install-alias.ps1"), "-ProfilePath", str(profile)],
                              env=env, capture_output=True, text=True)
    result = install()
    assert result.returncode == 0, result.stderr
    first = profile.read_bytes()
    assert install().returncode == 0
    assert profile.read_bytes() == first
    assert profile.read_text(encoding="utf-8-sig").startswith("# keep existing settings")
    assert Path(str(profile) + ".studentcrew.bak").read_bytes() == original
    # The function stands in for Herdr, so no real sessions are touched.
    script = tmp_path / "check.ps1"
    script.write_text("""param($CrewProfile)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
. $CrewProfile
function herdr { Write-Output ((Get-Location).Path); Write-Output ($args -join '|'); $global:LASTEXITCODE = 0 }
crew
""", encoding="utf-8")
    result = subprocess.run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), str(profile)],
                            env=env, cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", check=True)
    assert str(checkout) in result.stdout
    assert "--session|studentcrew" in result.stdout
    for conflict in ("function crew { 'other' }", "Set-Alias crew other"):
        profile.write_text(conflict, encoding="utf-8")
        assert install().returncode != 0
        assert profile.read_text(encoding="utf-8") == conflict
    if os.name == "nt":
        result = subprocess.run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                                 str(checkout / "bin/launch.ps1"), "--version"],
                                env=env, capture_output=True, text=True)
        assert result.returncode == 0, (result.stdout, result.stderr)
        assert "0." in result.stdout
