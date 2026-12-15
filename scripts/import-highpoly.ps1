$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$highDir = Join-Path $root 'assets\models\highpoly'
New-Item -ItemType Directory -Path $highDir -Force | Out-Null

$files = Get-ChildItem $highDir -Include *.glb,*.gltf,*.fbx -File -ErrorAction SilentlyContinue
if (-not $files) {
    Write-Host "Place high-poly meshes named after units (e.g. vanguard_ranger.glb, axiom_tessera.glb) in $highDir and re-run."
    exit 0
}

& 'D:\blender\blender.exe' --background --python (Join-Path $root 'assets\blender\normalize_highpoly.py')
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
