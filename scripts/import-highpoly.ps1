$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$highDir = Join-Path $root 'assets\models\highpoly'
New-Item -ItemType Directory -Path $highDir -Force | Out-Null

$files = Get-ChildItem (Join-Path $highDir '*') -Include *.glb,*.gltf,*.fbx -File -ErrorAction SilentlyContinue
if (-not $files) {
    Write-Host "Place high-poly meshes named after units (e.g. vanguard_ranger.glb, axiom_tessera.glb) in $highDir and re-run."
    exit 0
}

$blenderCandidates = @(
    "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe",
    "D:\blender\blender.exe"
)
$blenderExe = $blenderCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $blenderExe) {
    $cmd = Get-Command blender -ErrorAction SilentlyContinue
    if ($cmd) { $blenderExe = $cmd.Source }
}
if (-not $blenderExe) {
    Write-Error "Blender executable not found in standard paths or PATH."
    exit 1
}

& $blenderExe --background --python (Join-Path $root 'assets\blender\normalize_highpoly.py')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$targets = @(
    (Join-Path $root 'web-client\public\assets\models'),
    (Join-Path $root 'unreal-client\Content\Models'),
    (Join-Path $root 'unity-client\Assets\Models')
)
foreach ($dst in $targets) {
    New-Item -ItemType Directory -Path $dst -Force | Out-Null
    Copy-Item (Join-Path $root 'assets\models\*.glb') $dst -Force
}
Write-Host "Deployed normalized high-poly models to web-client, unreal-client, and unity-client!"
