param(
    [string]$Target = "keysight-34461a",

    [string]$Release,

    [string]$Resource,

    [string]$OutputRoot = ".tmp_tests\release_acceptance"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
$Python = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    $Python = Join-Path $RepoRoot ".venv/bin/python"
}
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw "Project Python executable not found: $(Join-Path $RepoRoot '.venv\Scripts\python.exe')"
}
. (Join-Path $PSScriptRoot "_validation_helpers.ps1")

$resolvedTarget = Resolve-ValidationTarget -Target $Target
$arguments = @("acceptance", "--target", $resolvedTarget, "--output-root", $OutputRoot)
if (-not [string]::IsNullOrWhiteSpace($Release)) {
    $arguments += @("--release", $Release)
}
if (-not [string]::IsNullOrWhiteSpace($Resource)) {
    $arguments += @("--resource", $Resource)
}
& $Python -E -s (Join-Path $PSScriptRoot "release_tool.py") @arguments
exit $LASTEXITCODE
