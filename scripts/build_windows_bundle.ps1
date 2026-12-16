param(
    [string]$DistPath = "dist",
    [string]$WorkRoot = "build",
    [string]$SourceRoot
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
$Python = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    $Python = Join-Path $RepoRoot ".venv/bin/python"
}
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw "Python executable not found: $(Join-Path $RepoRoot '.venv\Scripts\python.exe')"
}
$arguments = @("bundle", "--dist-path", $DistPath, "--work-root", $WorkRoot)
if (-not [string]::IsNullOrWhiteSpace($SourceRoot)) {
    $arguments += @("--source-root", $SourceRoot)
}
& $Python -E -s (Join-Path $PSScriptRoot "release_tool.py") @arguments
exit $LASTEXITCODE
