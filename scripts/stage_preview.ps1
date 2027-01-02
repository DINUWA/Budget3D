param([Parameter(Mandatory)][string]$Direct, [string]$Runtime = '')
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
if (!$Runtime) {
    if (Test-Path 'Budget3D Studio\resources\studio\python\python.exe') {
        $Runtime = 'Budget3D Studio\resources\studio\python'
    } else {
        $Shared = 'backend\.venv-shared'
        $HomePath = ((Get-Content "$Shared\pyvenv.cfg" | Where-Object { $_ -like 'home = *' }) -replace '^home = ', '')
        if (!$HomePath -or !(Test-Path "$HomePath\python.exe")) { throw 'Shared runtime base interpreter not found. Run scripts/setup.ps1 -RuntimeOnly first.' }
        $Runtime = Join-Path (Join-Path (Get-Location) '.runtime-cache') 'shared-python'
        if (Test-Path $Runtime) { Remove-Item -Recurse -Force $Runtime }
        New-Item -ItemType Directory -Force -Path $Runtime | Out-Null
        robocopy $HomePath $Runtime /E /MT:8 /XJ /R:1 /W:1 /NFL /NDL /NJH /NJS /NP /XD site-packages Scripts __pycache__ | Out-Null
        if ($LASTEXITCODE -ge 8) { throw 'Copying base Python failed' }
        robocopy "$Shared\Lib\site-packages" "$Runtime\Lib\site-packages" /E /MT:8 /XJ /R:1 /W:1 /NFL /NDL /NJH /NJS /NP /XD __pycache__ | Out-Null
        if ($LASTEXITCODE -ge 8) { throw 'Copying shared site-packages failed' }
    }
}
$Runtime = (Resolve-Path $Runtime).Path
if (!(Test-Path "$Runtime\python.exe") -or (Test-Path "$Runtime\pyvenv.cfg")) { throw 'Supply a standalone Python runtime' }
$Out = Join-Path (Get-Location) ("releases\preview-" + (Get-Date -Format yyyyMMdd-HHmmss))
$App = "$Out\app"
$Studio = "$App\resources\studio"
New-Item -ItemType Directory -Path $Studio | Out-Null
Write-Host $Out
function Copy-RuntimeTree($Source, $Target) {
    robocopy $Source $Target /MT:8 /E /XJ /R:1 /W:1 /NFL /NDL /NJH /NJS /NP /XD .git .venv __pycache__ weights .cache /XF *.safetensors *.ckpt *.pth.tar *.pt *.pyc *.before-* .env *.download *.partial
    if ($LASTEXITCODE -ge 8) { throw "Copy failed for $Source" }
}
Push-Location frontend
try {
    npm.cmd run build
    if ($LASTEXITCODE) { throw 'UI build failed' }
    Copy-RuntimeTree node_modules\electron\dist $App
    Rename-Item "$App\electron.exe" 'Budget3D Studio.exe'
    $Ui = "$Out\ui"
    New-Item -ItemType Directory $Ui | Out-Null
    Copy-Item dist,electron,package.json $Ui -Recurse
    node node_modules/@electron/asar/bin/asar.js pack $Ui "$App\resources\app.asar"
    if ($LASTEXITCODE) { throw 'ASAR packaging failed' }
} finally { Pop-Location }
New-Item -ItemType Directory "$Studio\backend" | Out-Null
Copy-Item backend\*.py "$Studio\backend"
& "$PSScriptRoot/stage_vecshape.ps1" -Studio $Studio
Copy-Item docs\BUDGET3D_RENDERER_LICENSE.txt $Studio
New-Item -ItemType File "$Studio\standalone.flag" | Out-Null
Copy-RuntimeTree 'Budget3D Studio\resources\studio\third_party\Budget3D'  "$Studio\third_party\Budget3D"
Copy-RuntimeTree $Runtime "$Studio\python"
& "$PSScriptRoot\stage_engines.ps1" -Studio $Studio -Direct (Resolve-Path $Direct).Path
Push-Location $Studio
try {
    & .\python\python.exe -I -B "$PSScriptRoot\check_preview.py"
    if ($LASTEXITCODE) { throw 'Standalone backend check failed' }
} finally { Pop-Location }
& "$PSScriptRoot\package_preview.ps1" -Stage $Out
