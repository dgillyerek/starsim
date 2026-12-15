$ErrorActionPreference = 'Stop'
$env:PATH = "$env:USERPROFILE\.cargo\bin;$env:PATH"

$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    Write-Host "Building sim-abi for wasm32-unknown-unknown (release)..."
    cargo build --release -p sim-abi --target wasm32-unknown-unknown
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    $wasmSrc = Join-Path $root "target\wasm32-unknown-unknown\release\sim_abi.wasm"
    $wasmDstDir = Join-Path $root "web-client\public"
    if (-not (Test-Path $wasmDstDir)) {
        New-Item -ItemType Directory -Path $wasmDstDir -Force | Out-Null
    }
    $wasmDst = Join-Path $wasmDstDir "sim_core.wasm"
    Copy-Item -Path $wasmSrc -Destination $wasmDst -Force
    Write-Host "Copied $wasmSrc -> $wasmDst ($((Get-Item $wasmDst).Length) bytes)"
}
finally {
    Pop-Location
}
