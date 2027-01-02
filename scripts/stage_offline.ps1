param([Parameter(Mandatory)][string]$Patch,[Parameter(Mandatory)][string]$Zip,[Parameter(Mandatory)][string]$Archive)
$ErrorActionPreference='Stop'
$Root=Split-Path -Parent $PSScriptRoot
$Work=Split-Path -Parent $Patch
$Comfy=if ($env:BUDGET3D_ULTRATEX_COMFY) { $env:BUDGET3D_ULTRATEX_COMFY } else { 'E:\ComfyUI-Easy-Install\ComfyUI-Easy-Install\ComfyUI' }
$Studio="$Patch\resources\studio"
$Mounts=@{
    "$Studio\third_party\ComfyUI-Ideogram"="$Root\third_party\ComfyUI-Ideogram"
    "$Studio\utx\ComfyUI"=$Comfy
    "$Studio\utx\python_embeded"=(Join-Path (Split-Path -Parent $Comfy) 'python_embeded')
}
$Names=Get-ChildItem -LiteralPath $Patch -Recurse -File | ForEach-Object {$_.FullName.Substring($Patch.Length+1)}
$Links=@()
Push-Location $Patch
try {
    foreach($Path in $Mounts.Keys){
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path) | Out-Null
        $Links+=New-Item -ItemType Junction -Path $Path -Target $Mounts[$Path]
    }
    & "$Root/backend/.venv-shared/Scripts/python.exe" -B "$PSScriptRoot/offline_files.py" $Patch "$Work/overlay.txt"
    if($LASTEXITCODE){throw 'Runtime inventory failed'}
    [IO.File]::AppendAllLines("$Work/overlay.txt",[string[]]$Names,[Text.UTF8Encoding]::new($false))
    & $Zip u -t7z -mx=1 -mmt=6 -scsUTF-8 -u- "-up1q1r2x2y2z2w2!$Work/studio.bin" $Archive "@$Work/overlay.txt"
    if ($LASTEXITCODE) {throw 'Studio packaging failed'}
} finally {
    Pop-Location
    foreach($Link in $Links){
        if((Get-Item -LiteralPath $Link.FullName).LinkType -eq 'Junction'){[IO.Directory]::Delete($Link.FullName,$false)}
    }
}
