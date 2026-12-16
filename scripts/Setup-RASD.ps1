param([ValidateSet('cuda', 'cpu')][string]$Backend = 'cuda')
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $project
try {
    py -3.11 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.11 environment creation failed' }
    $python = Join-Path $project '.venv\Scripts\python.exe'
    $index = if ($Backend -eq 'cuda') { 'cu128' } else { 'cpu' }
    & $python -m pip install --no-cache-dir --index-url "https://download.pytorch.org/whl/$index" torch==2.8.0 torchvision==0.23.0
    if ($LASTEXITCODE -ne 0) { throw 'PyTorch installation failed' }
    & $python -m pip install --no-cache-dir -r requirements.txt -r "requirements-onnx-$Backend.txt"
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
    & $python -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'Dependency verification failed' }
} finally {
    Pop-Location
}
