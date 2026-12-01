param(
    [string]$DistPath = (Join-Path $PSScriptRoot 'dist'),
    [string]$WorkPath = (Join-Path $PSScriptRoot 'build')
)

$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    & .\.venv\Scripts\python.exe make_icon.py
    if ($LASTEXITCODE -ne 0) { throw "Simge üretimi başarısız ($LASTEXITCODE)." }

    & .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean `
        --distpath $DistPath --workpath $WorkPath NOVA_Optimizer_v2.spec
    if ($LASTEXITCODE -ne 0) { throw "NOVA derlemesi başarısız ($LASTEXITCODE)." }

    Write-Host "Hazır: $(Join-Path $DistPath 'NOVA_Optimizer_v2.exe')"
}
finally {
    Pop-Location
}
