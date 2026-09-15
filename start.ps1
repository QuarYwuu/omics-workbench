$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$uvCommand = Get-Command uv -ErrorAction SilentlyContinue
$localUv = Join-Path $env:USERPROFILE '.local\bin\uv.exe'
if ($uvCommand) {
    $uvExecutable = $uvCommand.Source
} elseif (Test-Path -LiteralPath $localUv) {
    $uvExecutable = $localUv
} else {
    Write-Host 'First-time setup: installing uv from astral.sh (internet required)...'
    Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
    if (-not (Test-Path -LiteralPath $localUv)) { throw 'uv installation failed. See README.md for manual installation.' }
    $uvExecutable = $localUv
}
Write-Host 'Preparing the isolated Python environment. The first run may take several minutes...'
& $uvExecutable run --locked --managed-python python run.py @args
exit $LASTEXITCODE
