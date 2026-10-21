# Sourced by the POSIX launchers in bin/. Defines crew_find_python, which sets
# CREW_PY to the exact path of a Python >= 3.11 interpreter.
#
# Order: $CREW_PYTHON (must work if set), then python3, python3.14 ... python3.11,
# python. A plain python3 that is too old is skipped, so an older default python3
# does not hide a newer versioned one. On macOS, Apple's /usr/bin/python3 stub is
# never run when no developer tools are installed, because running it opens the
# Command Line Tools installer.

crew_apple_stub() {
  [ "$(uname -s 2>/dev/null)" = Darwin ] || return 1
  case "$1" in
    /usr/bin/python3 | /usr/bin/git) ;;
    *) return 1 ;;
  esac
  # xcode-select -p only reports the developer directory; it never opens a dialog.
  if xcode-select -p >/dev/null 2>&1; then return 1; fi
  return 0
}

crew_probe_python() {
  _crew_out=$("$1" "$_crew_bin/_pycheck.py" 2>/dev/null) || return 1
  [ -n "$_crew_out" ] || return 1
  CREW_PY=$_crew_out
}

crew_find_python() {
  CREW_PY=
  if [ -n "${CREW_PYTHON:-}" ]; then
    crew_probe_python "$CREW_PYTHON" && return 0
    echo "StudentCrew: CREW_PYTHON=$CREW_PYTHON is not a working Python 3.11 or newer." >&2
    return 1
  fi
  for _crew_name in python3 python3.14 python3.13 python3.12 python3.11 python; do
    _crew_path=$(command -v "$_crew_name" 2>/dev/null) || continue
    case "$_crew_path" in /*) ;; *) continue ;; esac  # skip aliases and functions
    crew_apple_stub "$_crew_path" && continue
    crew_probe_python "$_crew_path" && return 0
  done
  return 1
}

crew_python_missing() {
  echo "StudentCrew needs Python 3.11 or newer, and none was found on PATH." >&2
  echo "Run ./bin/setup for a local check and install options, or set CREW_PYTHON." >&2
}
