# Explicit opt-in; install for all hosts of the PowerShell edition running this.
param([string]$ProfilePath = $PROFILE.CurrentUserAllHosts)
$ErrorActionPreference = 'Stop'
$launch = (Join-Path $PSScriptRoot 'launch.ps1').Replace("'", "''")
$definition = "function global:crew { & '$launch' @args }"
$existing = if (Test-Path -LiteralPath $ProfilePath) {
    # Detect UTF-16/UTF-8 BOMs; refuse invalid no-BOM UTF-8 rather than damaging it.
    [System.IO.File]::ReadAllText($ProfilePath, [System.Text.UTF8Encoding]::new($false, $true))
} else { '' }
if (($existing -split '\r?\n') -contains $definition) {
    Write-Host "crew is already configured in $ProfilePath"
} else {
    if ($existing -match '(?im)^\s*(?:function\s+(?:(?:global|script|local):)?crew\b|(?:Set|New)-Alias\s+(?:-Name\s+)?[''"'']?crew\b)') {
        throw "$ProfilePath already defines crew; remove or rename that definition first."
    }
    $parent = Split-Path -Parent $ProfilePath
    if ($parent) { [System.IO.Directory]::CreateDirectory($parent) | Out-Null }
    # Preserve the original bytes before normalizing the whole profile to UTF-8 BOM.
    # Appending UTF-8 bytes directly would corrupt an existing UTF-16 profile.
    if ((Test-Path -LiteralPath $ProfilePath) -and -not (Test-Path -LiteralPath "$ProfilePath.studentcrew.bak")) {
        Copy-Item -LiteralPath $ProfilePath -Destination "$ProfilePath.studentcrew.bak"
    }
    $updated = $existing + "`n# StudentCrew optional shortcut (remove these two lines to uninstall)`n$definition`n"
    [System.IO.File]::WriteAllText($ProfilePath, $updated, [System.Text.UTF8Encoding]::new($true))
    Write-Host "Added crew to $ProfilePath"
}
$quotedProfile = $ProfilePath.Replace("'", "''")
Write-Host "Run: . '$quotedProfile'"
Write-Host 'Then run crew from any directory. Keep this checkout at its current path.'
