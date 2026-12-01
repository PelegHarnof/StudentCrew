"""StudentCrew first-time setup: check the tools this checkout needs and, only when
asked, install the missing ones from their official sources.

    ./bin/setup                  local inspection and a plan; changes nothing
    ./bin/setup --install        show the plan, ask once, install, then recheck
    ./bin/setup --install --yes  accept the shown plan without asking

Run through bin/setup (macOS, Linux, WSL) or bin\\setup.cmd / bin\\setup.ps1 (native
Windows); those entry points work before Python exists and choose the interpreter
the other launchers use. Working tools are reused whatever installed them. Setup
never upgrades, reinstalls or replaces a tool, signs you in, changes agent settings,
starts Herdr or sends a model request. The detect -> plan -> consent flow follows
firstmate's bootstrap (https://github.com/kunchenguid/firstmate).
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
PROBE_TIMEOUT = 15
FETCH_TIMEOUT = 300
DOCS = "docs/SETUP.md"

# Vendor installers run in their documented shells. Each vendor controls the
# current installer, downloaded version, and verification steps.
VENDOR = {
    "herdr": {"sh": ("sh", "https://herdr.dev/install.sh"), "ps1": "https://herdr.dev/install.ps1",
              "docs": "https://herdr.dev/docs/install/"},
    "codex": {"sh": ("sh", "https://chatgpt.com/codex/install.sh"), "ps1": "https://chatgpt.com/codex/install.ps1",
              "docs": "https://developers.openai.com/codex/cli"},
    "kiro": {"sh": ("bash", "https://cli.kiro.dev/install"), "ps1": "https://cli.kiro.dev/install.ps1",
             "docs": "https://kiro.dev/docs/cli/"},
    "agy": {"sh": ("bash", "https://antigravity.google/cli/install.sh"), "ps1": "https://antigravity.google/cli/install.ps1",
            "docs": "https://antigravity.google/product/antigravity-cli/"},
}
EFFECTS = {
    ("herdr", "posix"): "installs ~/.local/bin/herdr (HERDR_INSTALL_DIR overrides); prints a PATH hint instead of editing profiles",
    ("herdr", "windows"): "installs versioned releases under %USERPROFILE%\\.herdr; publishes %LOCALAPPDATA%\\Programs\\Herdr\\bin and updates your user PATH",
    ("codex", "posix"): "installs under ~/.codex/packages, links ~/.local/bin/codex and may add a PATH block to your shell profile",
    ("codex", "windows"): "installs under %LOCALAPPDATA%\\Programs\\OpenAI\\Codex and adds it to your user PATH",
    ("kiro", "macos"): "installs the standalone kiro-cli in ~/.local/bin",
    ("kiro", "posix"): "installs the standalone kiro-cli in ~/.local/bin (needs unzip)",
    ("kiro", "windows"): "installs the x64 MSI to C:\\Program Files\\Kiro-Cli; Windows may ask for administrator approval",
    ("agy", "posix"): "installs ~/.local/bin/agy and runs `agy install` to add it to your shell PATH",
    ("agy", "windows"): "installs %LOCALAPPDATA%\\agy\\bin\\agy.exe and adds it to your user PATH",
}
GIT_LINUX = {  # https://git-scm.com/install/linux
    "apt-get": ["apt-get", "install", "-y", "git"],
    "dnf": ["dnf", "install", "-y", "git"],
    "pacman": ["pacman", "-S", "--needed", "--noconfirm", "git"],
    "zypper": ["zypper", "--non-interactive", "install", "git"],
    "apk": ["apk", "add", "git"],
}
AUTH_STEPS = ("codex: run `codex` once and sign in", "kiro-cli: run `kiro-cli login`",
              "agy: start `agy` once and complete its browser sign-in")


class SetupError(Exception):
    pass


# ---------------------------------------------------------------- platform

@dataclass
class Platform:
    os: str            # macos | linux | wsl | windows | anything else is unsupported
    arch: str          # x86_64 | arm64 | raw machine name
    libc: str = ""     # Linux: glibc or "" (musl/unknown)
    distro: str = ""
    wsl: int = 0

    @property
    def posix(self) -> bool:
        return self.os in ("macos", "linux", "wsl")

    @property
    def label(self) -> str:
        names = {"macos": "macOS", "linux": "Linux", "windows": "native Windows (experimental)",
                 "wsl": f"Linux on WSL {self.wsl}"}
        extra = f", {self.distro}" if self.distro else ""
        return f"{names.get(self.os, self.os)} {self.arch}{extra}"


def _read(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def detect_platform() -> Platform:
    # CREW_SETUP_* variables exist for isolated fixture runs (see docs/SETUP.md).
    name = os.environ.get("CREW_SETUP_PLATFORM") or {"darwin": "macos", "win32": "windows"}.get(sys.platform, sys.platform)
    wsl = 0
    if name.startswith("linux"):
        name = "linux"
        release = _read(os.environ.get("CREW_SETUP_KERNEL_RELEASE", "/proc/sys/kernel/osrelease")).lower()
        if "microsoft" in release:
            name, wsl = "wsl", 2 if "wsl2" in release else 1
    elif name in ("wsl", "wsl1"):
        name, wsl = "wsl", 1 if name == "wsl1" else 2
    machine = (os.environ.get("CREW_SETUP_ARCH") or platform.machine()).lower()
    arch = {"amd64": "x86_64", "x64": "x86_64", "aarch64": "arm64"}.get(machine, machine)
    plat = Platform(name, arch, wsl=wsl)
    if name in ("linux", "wsl"):
        plat.libc = os.environ.get("CREW_SETUP_LIBC", platform.libc_ver()[0])
        fields = dict(re.findall(r'^([A-Z_]+)="?([^"\n]*)"?$',
                                 _read(os.environ.get("CREW_SETUP_OS_RELEASE", "/etc/os-release")), re.M))
        plat.distro = fields.get("PRETTY_NAME") or fields.get("ID", "")
    return plat


def support_notes(plat: Platform) -> list[str]:
    if plat.os == "macos":
        return ["macOS: live crew workflow coverage on Apple Silicon. See the validation guide for coverage."]
    if plat.os == "linux":
        return ["Linux: covered by CI fixture tests only; the full agent workflow has not been run on Linux yet."]
    if plat.os == "wsl":
        notes = ["WSL 2 is the Linux route on Windows. The full agent workflow has not been run on WSL yet."]
        if str(ROOT).startswith("/mnt/"):
            notes.append(f"This checkout is on the Windows filesystem ({ROOT}); clone it under your Linux home (~/) instead.")
        return notes
    if plat.os == "windows":
        return ["Native Windows is experimental: Herdr's native Windows support is generally available with limitations, "
                "but Kiro CLI is x64-only there and the full StudentCrew workflow has not been exercised. "
                f"WSL 2 is the alternative; see {DOCS}."]
    return []


def unsupported_reason(plat: Platform) -> str | None:
    if plat.os not in ("macos", "linux", "wsl", "windows"):
        return f"{plat.os} is not a supported platform (macOS, Linux, WSL 2 or native Windows)."
    if plat.os == "wsl" and plat.wsl == 1:
        return "WSL 1 is not supported; convert the distribution with `wsl --set-version <distro> 2` from Windows."
    return None


# ---------------------------------------------------------------- probing

def run(cmd: list[str], timeout: float = PROBE_TIMEOUT, cwd=None) -> tuple[int | None, str]:
    """Run a read-only probe with no stdin, so nothing can wait for an answer."""
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              stdin=subprocess.DEVNULL, timeout=timeout, cwd=cwd)
    except subprocess.TimeoutExpired:
        return None, f"timed out after {timeout:.0f}s"
    except OSError as error:
        return None, str(error)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def first_line(text: str) -> str:
    return next((line.strip() for line in text.splitlines() if line.strip()), "")


def path_matches(name: str, search_path: str) -> list[str]:
    """Every copy of `name` on the search path, in order, without duplicates."""
    found, seen = [], set()
    for folder in search_path.split(os.pathsep):
        if not folder:
            continue
        hit = shutil.which(name, path=folder)
        if hit:
            key = os.path.normcase(os.path.realpath(hit))
            if key not in seen:
                seen.add(key)
                found.append(hit)
    return found


def vendor_dirs(plat: Platform) -> list[Path]:
    """Default install folders of the official installers, for 'installed but not on PATH'."""
    override = os.environ.get("CREW_SETUP_VENDOR_DIRS")
    if override is not None:
        return [Path(p) for p in override.split(os.pathsep) if p]
    if plat.os == "windows":
        local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        programs = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        return [local / "Programs" / "OpenAI" / "Codex" / "bin", local / "Programs" / "Herdr" / "bin",
                local / "agy" / "bin", programs / "Kiro-Cli"]
    return [Path.home() / ".local" / "bin"]


def refreshed_path(plat: Platform) -> str:
    """PATH for the post-install recheck. Windows installers update the registry
    PATH, which a running process does not see, so read it back (read-only)."""
    path = os.environ.get("PATH", "")
    if plat.os == "windows" and sys.platform == "win32":
        import winreg
        keys = ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                (winreg.HKEY_CURRENT_USER, "Environment"))
        for root, sub in keys:
            try:
                with winreg.OpenKey(root, sub) as key:
                    path += os.pathsep + os.path.expandvars(winreg.QueryValueEx(key, "Path")[0])
            except OSError:
                pass
    return path


def apple_stub(path: str, plat: Platform) -> bool:
    """Apple's /usr/bin/git and /usr/bin/python3 open the Command Line Tools installer
    when no developer directory exists. Detect that without running them."""
    if plat.os != "macos" or path not in ("/usr/bin/git", "/usr/bin/python3"):
        return False
    code, _ = run(["xcode-select", "-p"])
    return code != 0


def owner_hint(path: str) -> str:
    """Narrow, read-only hint from the resolved path; never a package inventory."""
    real = os.path.realpath(path).replace("\\", "/")
    if "/node_modules/" in real:
        return "looks npm-managed (resolves inside node_modules)"
    if "/Cellar/" in real or "/Caskroom/" in real:
        return "looks Homebrew-managed (resolves inside Homebrew's Cellar/Caskroom)"
    if "/.codex/packages/standalone/" in real:
        return "looks like the Codex standalone installer"
    return "installer unknown"


def has_flag(text: str, flag: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(flag)}(?![\w-])", text) is not None


@dataclass
class Finding:
    key: str
    label: str
    command: str
    status: str = "missing"  # ok | missing | broken | incompatible | not-on-path | windows-binary | apple-stub
    path: str = ""
    version: str = ""
    notes: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    @property
    def installable(self) -> bool:
        return self.status in ("missing", "windows-binary", "apple-stub")


TOOLS = (("git", "Git", "git"), ("herdr", "Herdr", "herdr"), ("codex", "Codex CLI", "codex"),
         ("kiro", "Kiro CLI", "kiro-cli"), ("agy", "Antigravity CLI", "agy"))


def load_config() -> dict:
    base = json.loads((ROOT / "config" / "agents.json").read_text(encoding="utf-8"))
    local = ROOT / "config" / "agents.local.json"
    if local.is_file():
        extra = json.loads(local.read_text(encoding="utf-8"))
        base["agents"] = {**base.get("agents", {}), **extra.pop("agents", {})}
        base.update(extra)
    return base


def profile_flags(cfg: dict, kind: str):
    """(profile, required?, subcommand, --flags) for each configured profile of `kind`.
    Profiles beyond the defaults (e.g. agy-unattended) are optional."""
    required = {"kiro", "agy", cfg.get("reviewer", "agy")}
    for name, profile in cfg.get("agents", {}).items():
        if profile.get("kind") != kind:
            continue
        args = [str(a) for a in profile.get("args", [])]
        sub = []
        for arg in args:
            if arg.startswith("-"):
                break
            sub.append(arg)
        yield name, name in required, sub, [a.split("=", 1)[0] for a in args if a.startswith("--")]


def capability_problems(key: str, exe: str, cfg: dict, notes: list[str]) -> list[str]:
    """CLI options StudentCrew relies on, read from --help. No chat, login or model call."""
    missing: list[str] = []

    def help_text(*args):
        code, out = run([exe, *args, "--help"])
        if code != 0:
            missing.append(f"`{' '.join([Path(exe).name, *args, '--help'])}` failed: {first_line(out)[:120]}")
            return ""
        return out

    if key == "git":
        # --path-format (Git 2.31) is used by crew; --end-of-options in rev-parse came earlier (2.30).
        with tempfile.TemporaryDirectory(prefix="crew-setup-git-") as tmp:
            code, out = run([exe, "-c", "init.defaultBranch=main", "init", "-q", tmp])
            if code == 0:
                code, out = run([exe, "-C", tmp, "rev-parse", "--path-format=absolute", "--git-common-dir"])
            line = first_line(out)
            if code != 0 or not os.path.isabs(line):
                missing.append("git rev-parse --path-format=absolute is not supported (needs Git 2.31 or newer)")
    elif key == "herdr":
        kinds = sorted({p.get("kind") for p in cfg.get("agents", {}).values() if p.get("kind")})
        text = help_text("agent", "start")
        missing += [f"`herdr agent start` has no --kind {k}" for k in kinds if text and not re.search(rf"\b{re.escape(k)}\b", text)]
        text = help_text("tab", "create")
        missing += [f"`herdr tab create` lacks {f}" for f in ("--cwd", "--label", "--no-focus", "--env") if text and not has_flag(text, f)]
        help_text("pane", "run")
        text = help_text("pane", "process-info")
        if text and not has_flag(text, "--pane"):
            missing.append("`herdr pane process-info` lacks --pane")
    elif key == "codex":
        text = help_text()
        missing += [f"`codex --help` lacks {flag}" for flag in ("--remote", "--remote-auth-token-env")
                    if text and not has_flag(text, flag)]
        text = help_text("app-server")
        missing += [f"`codex app-server --help` lacks {flag}" for flag in ("--listen", "--ws-auth", "--ws-token-file")
                    if text and not has_flag(text, flag)]
        if cfg.get("wake", {}).get("mode", "codex-queue") == "codex-queue":
            text = help_text("queue")
            missing += [f"`codex queue --help` lacks {flag}" for flag in
                        ("--thread", "--message", "--remote", "--remote-auth-token-env")
                        if text and not has_flag(text, flag)]
    elif key in ("kiro", "agy"):
        cache: dict[tuple, str] = {}
        for name, required, sub, flags in profile_flags(cfg, key):
            if tuple(sub) not in cache:
                code, out = run([exe, *sub, "--help"])
                cache[tuple(sub)] = out if code == 0 else ""
            text = cache[tuple(sub)]
            absent = [f for f in flags if not has_flag(text, f)]
            if absent:
                where = f"`{' '.join([Path(exe).name, *sub, '--help'])}`"
                message = f"profile {name}: {', '.join(absent)} not listed in {where}"
                (missing if required else notes).append(message + ("" if required else " (optional profile)"))
    return missing


def check_tool(key: str, label: str, command: str, plat: Platform, search_path: str, cfg: dict) -> Finding:
    finding = Finding(key, label, command)
    matches = path_matches(command, search_path)
    if not matches:
        for folder in vendor_dirs(plat):
            hit = shutil.which(command, path=str(folder))
            if hit:
                finding.status, finding.path = "not-on-path", hit
                finding.problems.append(f"installed at {hit}, but {folder} is not on PATH. Open a new terminal "
                                        "(installers update your profile/user PATH) or add it to PATH; nothing to reinstall.")
                return finding
        return finding
    stubs = [m for m in matches if apple_stub(m, plat)]
    if stubs and len(stubs) < len(matches):  # a real copy exists later on PATH; never run the stub
        finding.notes += [f"skipped Apple's stub at {m} (Command Line Tools not installed)" for m in stubs]
        matches = [m for m in matches if m not in stubs]
    first = finding.path = matches[0]
    for other in matches[1:]:
        finding.notes.append(f"also on PATH, not used: {other}")
    if apple_stub(first, plat):
        finding.status = "apple-stub"
        finding.problems.append("this is Apple's stub; the Command Line Tools are not installed (not run).")
        return finding
    real = os.path.realpath(first)
    if plat.os == "wsl" and any(re.match(r"^/mnt/[a-z]/", p) or p.lower().endswith(".exe") for p in (first, real)):
        finding.status = "windows-binary"
        finding.problems.append("this is a Windows installation seen through WSL; StudentCrew in WSL needs the Linux build.")
        return finding
    code, out = run([first, "--version"])
    if code != 0:
        finding.status = "broken"
        finding.problems.append(f"found but does not run ({first_line(out)[:120] or f'exit {code}'}); {owner_hint(first)}. "
                                "Repair or remove it with whatever installed it; setup will not overwrite it.")
        for other in matches[1:]:
            other_code, _ = run([other, "--version"])  # stubs were removed from matches above
            if other_code == 0:
                finding.problems.append(f"a working copy is shadowed at {other}; reorder PATH to use it.")
                break
        return finding
    finding.version = first_line(out)
    problems = capability_problems(key, first, cfg, finding.notes)
    if key == "kiro":
        version = re.search(r"\b(\d+)\.\d+\.\d+\b", finding.version)
        if not version or int(version[1]) < 3:
            problems.append("Kiro CLI 3 or newer is required for StudentCrew's V3 Autonomous handoff.")
    if problems:
        finding.status = "incompatible"
        finding.problems += problems
        finding.problems.append(f"{owner_hint(first)}; update it with that installer. Setup does not upgrade existing tools.")
        return finding
    finding.status = "ok"
    return finding


def python_finding(plat: Platform) -> Finding:
    finding = Finding("python", "Python", "python", status="ok", path=sys.executable,
                      version=f"Python {platform.python_version()}")
    if sys.version_info < (3, 11):
        finding.status = "incompatible"
        finding.problems.append("StudentCrew needs Python 3.11 or newer; start setup through bin/setup or bin\\setup.cmd.")
        return finding
    if plat.posix:
        code, out = run(["sh", "-c", '_crew_bin="$1"; . "$1/_python.sh"; crew_find_python && printf %s "$CREW_PY"',
                         "sh", str(ROOT / "bin")])
        launcher = out.strip() if code == 0 else ""
        if launcher and os.path.realpath(launcher) != os.path.realpath(sys.executable):
            finding.notes.append(f"bin/crew would use {launcher}, not this interpreter (set CREW_PYTHON to choose one).")
        elif launcher:
            finding.notes.append("bin/crew, bin/live-check and the watcher use this interpreter.")
        default = shutil.which("python3")
        if default and os.path.realpath(default) != os.path.realpath(sys.executable):
            if apple_stub(default, plat):
                finding.notes.append("plain python3 is Apple's stub (not run); use the bin/ launchers.")
            else:
                code, out = run([default, "-c", "import sys; print('%d.%d.%d' % sys.version_info[:3])"])
                found = re.match(r"(\d+)\.(\d+)", out.strip()) if code == 0 else None
                if found and (int(found[1]), int(found[2])) < (3, 11):
                    finding.notes.append(f"plain python3 is {out.strip()} ({default}); run ./bin/crew, not python3 bin/crew.py.")
    else:
        finding.notes.append("bin\\*.cmd launchers choose Python the same way (bin\\_python.cmd).")
    return finding


def inspect(plat: Platform, search_path: str, cfg: dict) -> list[Finding]:
    return [python_finding(plat)] + [check_tool(k, label, cmd, plat, search_path, cfg) for k, label, cmd in TOOLS]


# ---------------------------------------------------------------- planning

@dataclass
class Action:
    key: str
    title: str
    source: str
    display: str
    effects: str = ""
    argv: list[str] | None = None        # run as-is
    script: tuple[str, str] | None = None  # (shell, url): fetch with curl, then run with that shell
    manual: str = ""                     # set when setup cannot do this step for you


def _sudo(argv: list[str]) -> list[str] | None:
    if os.name != "nt" and hasattr(os, "geteuid") and os.geteuid() == 0:
        return argv
    return ["sudo", *argv] if shutil.which("sudo") else None


def git_action(plat: Platform) -> Action:
    if plat.os == "macos":
        if shutil.which("brew"):
            return Action("git", "Install Git with your existing Homebrew", "https://git-scm.com/install/mac",
                          "brew install git", "adds Homebrew's git formula", argv=["brew", "install", "git"])
        return Action("git", "Install Apple's Command Line Tools (includes Git)", "https://git-scm.com/install/mac",
                      "xcode-select --install", "opens Apple's installer window; finish it there, then rerun setup",
                      argv=["xcode-select", "--install"])
    if plat.os in ("linux", "wsl"):
        for manager, argv in GIT_LINUX.items():
            if shutil.which(manager):
                full = _sudo(argv)
                if full is None:
                    break
                return Action("git", f"Install Git from your distribution ({manager})", "https://git-scm.com/install/linux",
                              " ".join(full), "system package; asks for your sudo password if needed", argv=full)
        return Action("git", "Install Git", "https://git-scm.com/install/linux", "",
                      manual="Install Git with your distribution's package manager (see https://git-scm.com/install/linux).")
    return Action("git", "Install Git for Windows", "https://git-scm.com/install/windows", "",
                  manual="Download the official Git for Windows installer from https://git-scm.com/install/windows "
                         "(git-scm.com notes the winget Git.Git package is not maintained by Git for Windows).")


def vendor_action(key: str, label: str, plat: Platform) -> Action:
    info = VENDOR[key]
    manual_text = f"Follow the official instructions at {info['docs']}."
    if plat.arch not in ("x86_64", "arm64"):
        return Action(key, f"Install {label}", info["docs"], "", manual=f"{plat.arch} is not a supported architecture. {manual_text}")
    if plat.os == "windows":
        if key == "kiro" and plat.arch != "x86_64":
            return Action(key, f"Install {label}", info["docs"], "",
                          manual=f"Kiro's Windows installer only provides an x64 MSI; setup will not run it on {plat.arch}. {manual_text}")
        shell = shutil.which("powershell") or shutil.which("pwsh") or "powershell"
        script = f"irm -TimeoutSec {FETCH_TIMEOUT} '{info['ps1']}' | iex"
        argv = [shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script]
        return Action(key, f"Install {label} with the official installer", info["ps1"],
                      f'{Path(shell).stem} -NoProfile -ExecutionPolicy Bypass -Command "{script}"',
                      EFFECTS[(key, "windows")] + "; execution policy is bypassed for that one process only", argv=argv)
    if plat.os in ("linux", "wsl") and plat.libc != "glibc":
        return Action(key, f"Install {label}", info["docs"], "",
                      manual=f"setup only runs vendor installers on glibc Linux; this system's C library was not "
                             f"recognised as glibc (musl builds may exist but are unverified here). {manual_text}")
    shell, url = info["sh"]
    blockers = [tool for tool in ("curl", shell) if not shutil.which(tool)]
    if key == "kiro" and plat.os != "macos" and not shutil.which("unzip"):
        blockers.append("unzip")
    effects = EFFECTS.get((key, plat.os)) or EFFECTS[(key, "posix")]
    if blockers:
        return Action(key, f"Install {label}", url, "",
                      manual=f"the official installer needs {', '.join(blockers)}; install that first, then rerun setup.")
    return Action(key, f"Install {label} with the official installer", url,
                  f"curl -fsSL {url} -o <temp file> && {shell} <temp file>", effects, script=(shell, url))


def make_plan(findings: list[Finding], plat: Platform) -> list[Action]:
    plan = []
    for f in findings:
        if f.installable:
            plan.append(git_action(plat) if f.key == "git" else vendor_action(f.key, f.label, plat))
    return plan


# ---------------------------------------------------------------- output

def print_findings(findings: list[Finding]) -> None:
    for f in findings:
        detail = "  ".join(x for x in (f.version, f.path) if x)
        print(f"{f.label:<16}{f.status:<15}{detail}")
        for line in f.problems:
            print(f"{'':<16}! {line}")
        for line in f.notes:
            print(f"{'':<16}- {line}")


def print_plan(plan: list[Action]) -> None:
    for i, action in enumerate(plan, 1):
        if action.manual:
            print(f"  {i}. {action.title}: manual step. {action.manual}")
            continue
        print(f"  {i}. {action.title}\n     run:     {action.display}\n     source:  {action.source}")
        if action.effects:
            print(f"     effects: {action.effects}")


def print_limits(plat: Platform) -> None:
    live_check = r"bin\live-check.cmd" if plat.os == "windows" else "./bin/live-check"
    print("\nNot checked by setup: sign-in and account/model access, the Herdr server and socket, and the full "
          "crew workflow. Sign in separately (" + "; ".join(AUTH_STEPS) + f"), then run {live_check} from a "
          f"Herdr shell; it sends AGY one small real prompt, and --kiro also spends Kiro credits. See {DOCS}.")
    for note in support_notes(plat):
        print(f"Platform: {note}")


# ---------------------------------------------------------------- installing

def install_timeout() -> float:
    return float(os.environ.get("CREW_SETUP_INSTALL_TIMEOUT", "1800"))


def execute(action: Action) -> str | None:
    """Run one action; return an error message, or None on success."""
    timeout = install_timeout()
    try:
        if action.script:
            shell, url = action.script
            with tempfile.TemporaryDirectory(prefix="crew-setup-") as tmp:
                target = Path(tmp) / "install-script"
                code, out = run(["curl", "--proto", "=https", "--tlsv1.2", "-fsSL", "--connect-timeout", "20",
                                 "--max-time", str(FETCH_TIMEOUT), "-o", str(target), url], timeout=FETCH_TIMEOUT + 30)
                if code != 0 or not target.is_file():
                    return f"download of {url} failed: {first_line(out)[:160] or f'exit {code}'}"
                proc = subprocess.run([shell, str(target)], timeout=timeout)
        else:
            proc = subprocess.run(action.argv, timeout=timeout)
    except subprocess.TimeoutExpired:
        return f"stopped after {timeout:.0f}s without finishing"
    except OSError as error:
        return str(error)
    return None if proc.returncode == 0 else f"exited with status {proc.returncode}"


def confirm(count: int) -> bool:
    if not sys.stdin.isatty():
        print("\nNot confirmed: no terminal to ask. Re-run with --install --yes to accept this plan. No changes made.")
        return False
    try:
        answer = input(f"\nInstall the {count} item(s) above? [y/N] ")
    except EOFError:
        answer = ""
    if answer.strip().lower() not in ("y", "yes"):
        print("Declined. No changes made.")
        return False
    return True


# ---------------------------------------------------------------- main

def parse_args(argv):
    parser = argparse.ArgumentParser(prog="setup", description="Check (and optionally install) what StudentCrew needs.")
    parser.add_argument("--install", action="store_true", help="install missing tools after showing the plan and asking once")
    parser.add_argument("--yes", "-y", action="store_true", help="with --install: accept the plan without asking")
    args = parser.parse_args(argv)
    if args.yes and not args.install:
        parser.error("--yes only applies together with --install; nothing was installed")
    return args


def main(argv=None) -> int:
    args = parse_args(argv)
    plat = detect_platform()
    mode = "install" if args.install else "check only; nothing is downloaded or changed"
    print(f"StudentCrew setup · {plat.label} · {mode}\n")
    try:
        cfg = load_config()
    except (OSError, ValueError) as error:
        print(f"config error: {error}")
        return 1
    reason = unsupported_reason(plat)
    findings = inspect(plat, os.environ.get("PATH", ""), cfg)
    print_findings(findings)
    if plat.os == "macos":
        brew = shutil.which("brew")
        print(f"\nHomebrew: {'found at ' + brew if brew else 'not found'} (optional; only used for Git if already installed)")

    if reason:
        print(f"\nUnsupported: {reason} Setup will not install anything here; see {DOCS}.")
        print_limits(plat)
        return 1
    plan = make_plan(findings, plat)
    blocked = [f for f in findings if f.status not in ("ok",) and not f.installable]
    if not plan:
        print_limits(plat)
        if blocked:
            print("\nResult: some tools need attention (see ! lines). Setup changes nothing for existing tools.")
            return 1
        print("\nResult: every required tool is installed and lists the CLI options StudentCrew uses. "
              "That is not proof of sign-in or a working crew; see above.")
        return 0

    print("\nPlan:")
    print_plan(plan)
    runnable = [a for a in plan if not a.manual]
    if not args.install:
        print_limits(plat)
        entry = "bin\\setup.cmd" if plat.os == "windows" else "./bin/setup"
        print(f"\nNothing was changed. Run {entry} --install to apply the plan.")
        return 1
    if not runnable:
        print_limits(plat)
        print("\nNothing setup can install automatically; complete the manual steps above, then rerun setup.")
        return 1
    if not args.yes and not confirm(len(runnable)):
        return 1

    results = {}
    for action in runnable:
        print(f"\n==> {action.title}", flush=True)
        results[action.key] = execute(action)

    print("\nRechecking with the refreshed PATH ...\n")
    after = inspect(plat, refreshed_path(plat), cfg)
    print_findings(after)
    by_key = {f.key: f for f in after}
    print("\nSummary:")
    for action in plan:
        f = by_key[action.key]
        if action.manual:
            state = "manual step remaining"
        elif results.get(action.key):
            state = f"failed: {results[action.key]}"
        elif f.status == "ok":
            state = "installed and launchable"
        elif f.status == "not-on-path":
            state = "installed, but not on this terminal's PATH yet (open a new terminal and rerun setup)"
        else:
            state = f"installer finished, but the tool is still {f.status}"
        print(f"  {action.title}: {state}")
    print_limits(plat)
    ready = all(f.status == "ok" for f in after)
    print("\nResult: " + ("all required tools are installed. Sign in to each agent next." if ready else
                          "not finished. Completed installs are kept; rerun setup after fixing the items above."))
    return 0 if ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
