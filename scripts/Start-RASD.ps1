param(
    [int]$Port = 8765,
    [ValidateSet('auto', 'cpu', 'cuda', 'mps')][string]$Device = 'auto',
    [string]$Model
)
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$python = Join-Path $project '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    $python = Join-Path (Split-Path -Parent (Split-Path -Parent $project)) 'work\rasd-venv\Scripts\python.exe'
}
if (-not (Test-Path -LiteralPath $python)) {
    throw 'Python environment is absent. Run scripts/Setup-RASD.ps1 first.'
}
$env:RASD_DEVICE = $Device
if ($Model) { $env:RASD_MODEL = $Model }
Push-Location -LiteralPath $project
try {
    Write-Host "RASD dashboard: http://127.0.0.1:$Port"
    & $python -m uvicorn backend.app:app --host 127.0.0.1 --port $Port
    if ($LASTEXITCODE -ne 0) { throw "Dashboard exited with code $LASTEXITCODE" }
} finally {
    Pop-Location
}
