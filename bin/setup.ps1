# StudentCrew setup for native Windows (experimental). See docs/SETUP.md.
#
#   bin\setup.cmd                  local check and plan; changes nothing
#   bin\setup.cmd --install        show the plan, ask once, install, recheck
#   bin\setup.cmd --install --yes  accept the shown plan without asking
#
# Works before Python exists. It finds Python >= 3.11 in the same order as
# bin\_python.cmd (CREW_PYTHON, py -3/-3.14..-3.11, python.exe on PATH) and runs
# bin\setup.py. It never runs the Microsoft Store python aliases and does not
# install Python itself: without Python it reports what it can and links the
# official installer.
$ErrorActionPreference = 'Continue'
$bin = $PSScriptRoot
$check = Join-Path $bin '_pycheck.py'

$forward = @()
$install = $false
$yes = $false
foreach ($arg in $args) {
    switch -Regex ([string]$arg) {
        '^-{1,2}install$' { $install = $true; $forward += '--install'; continue }
        '^(-{1,2}yes|-y)$' { $yes = $true; $forward += '--yes'; continue }
        '^(-{1,2}help|-h|/\?)$' { $forward += '--help'; continue }
        default { $forward += [string]$arg }
    }
}

function Test-Python([string]$exe, [string[]]$pre) {
    try { $out = & $exe @pre $check 2>$null } catch { return $null }
    if ($LASTEXITCODE -eq 0 -and $out) { return @{ Exe = $exe; Pre = $pre } }
    return $null
}

function Find-Python {
    if ($env:CREW_PYTHON) { return Test-Python $env:CREW_PYTHON @() }
    if (Get-Command py -CommandType Application -ErrorAction SilentlyContinue) {
        foreach ($v in '-3', '-3.14', '-3.13', '-3.12', '-3.11') {
            $found = Test-Python 'py' @($v)
            if ($found) { return $found }
        }
    }
    foreach ($cmd in @(Get-Command python -CommandType Application -All -ErrorAction SilentlyContinue)) {
        if ($cmd.Source -match '\\WindowsApps\\') { continue }
        $found = Test-Python $cmd.Source @()
        if ($found) { return $found }
    }
    return $null
}

$python = Find-Python
if ($python) {
    $pre = @($python.Pre)
    & $python.Exe @pre (Join-Path $bin 'setup.py') @forward
    exit $LASTEXITCODE
}

if ($forward -contains '--help') { Get-Content -LiteralPath $PSCommandPath -TotalCount 6 | ForEach-Object { $_ -replace '^# ?', '' }; exit 0 }
if ($yes -and -not $install) {
    [Console]::Error.WriteLine('setup: --yes only applies together with --install; nothing was installed')
    exit 2
}

$mode = if ($install) { 'install' } else { 'check only; nothing is downloaded or changed' }
Write-Output "StudentCrew setup - native Windows (experimental) - $mode"
Write-Output ''
if ($env:CREW_PYTHON) {
    Write-Output "Python          broken         CREW_PYTHON=$($env:CREW_PYTHON) is not a working Python 3.11 or newer"
} else {
    Write-Output 'Python          missing        StudentCrew needs Python 3.11 or newer'
}
foreach ($cmd in @(Get-Command python, python3 -CommandType Application -All -ErrorAction SilentlyContinue)) {
    if ($cmd.Source -match '\\WindowsApps\\') {
        Write-Output "                - $($cmd.Source): Microsoft Store alias (not run)"
    } else {
        Write-Output "                - $($cmd.Source): too old or not working"
    }
}
Write-Output ''
Write-Output 'The full check of Git, Herdr, Codex, Kiro CLI and AGY runs once Python is available. On PATH now:'
foreach ($tool in 'git', 'herdr', 'codex', 'kiro-cli', 'agy') {
    $found = Get-Command $tool -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    $where = if ($found) { $found.Source } else { 'not found' }
    Write-Output "                - ${tool}: $where"
}
Write-Output ''
Write-Output 'Plan:'
Write-Output '  1. Install Python: manual step. Install Python 3.11 or newer (3.13 is the CI-tested line) with the official'
Write-Output '     installer from https://www.python.org/downloads/windows/, open a new terminal, then run bin\setup.cmd again.'
Write-Output '     Setup does not install Python on Windows and never opens the Microsoft Store.'
Write-Output ''
Write-Output 'Nothing was changed. Not checked by setup: sign-in, the Herdr server and the crew workflow; see docs/SETUP.md.'
exit 1
