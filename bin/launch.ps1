# Optional crew shortcut for native Windows PowerShell 5.1 and PowerShell 7.
$ErrorActionPreference = 'Stop'
if ($args.Count -gt 0) {
    & (Join-Path $PSScriptRoot 'crew.cmd') @args
    exit $LASTEXITCODE
}
if ($env:HERDR_ENV -eq '1') {
    & (Join-Path $PSScriptRoot 'coordinator.cmd')
    exit $LASTEXITCODE
}
if (-not (Get-Command herdr -ErrorAction SilentlyContinue)) {
    throw 'StudentCrew: herdr is not on PATH. Run bin\setup.cmd from the checkout.'
}
Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
    Write-Host 'Opening StudentCrew in Herdr. In its shell, run crew to start the coordinator.'
    & herdr --session studentcrew
    $crewExit = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $crewExit
