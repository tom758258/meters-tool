param(
    [string]$Version,
    [string]$ReleaseRoot = "release"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
$Python = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw "Project Python executable not found: $Python"
}
$arguments = @("build", "--release-root", $ReleaseRoot)
if (-not [string]::IsNullOrWhiteSpace($Version)) {
    $arguments += @("--version", $Version)
}
& $Python -E -s (Join-Path $PSScriptRoot "release_tool.py") @arguments
exit $LASTEXITCODE
