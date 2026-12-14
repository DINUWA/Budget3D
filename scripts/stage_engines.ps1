param([Parameter(Mandatory)][string]$Studio,[Parameter(Mandatory)][string]$Direct)
$ErrorActionPreference='Stop'
function Copy-EngineTree($From,$To,$Skip=@()){
    robocopy $From $To /E /MT:8 /XJ /R:1 /W:1 /NFL /NDL /NJH /NJS /NP /XD .git .runtime __pycache__ .cache .venv @Skip /XF *.pyc *.before-* *.safetensors *.ckpt *.pt *.env *.log *.download
    if($LASTEXITCODE -ge 8){throw "Failed to copy $From"}
}
function Export-PythonRuntime($Venv,$Target){
    $HomePath=((Get-Content "$Venv\pyvenv.cfg" | Where-Object {$_ -like 'home = *'}) -replace '^home = ','')
    if(!$HomePath -or !(Test-Path "$HomePath\python.exe")){throw "Missing base interpreter for $Venv"}
    Copy-EngineTree $HomePath $Target @('site-packages','Scripts')
    Copy-EngineTree "$Venv\Lib\site-packages" "$Target\Lib\site-packages"
}
$D3="$Studio\third_party\ComfyUI-Direct3D-V3"
Copy-EngineTree third_party\ComfyUI "$Studio\third_party\ComfyUI" @("$PWD\third_party\ComfyUI\models","$PWD\third_party\ComfyUI\user","$PWD\third_party\ComfyUI\input","$PWD\third_party\ComfyUI\output","$PWD\third_party\ComfyUI\temp")
if (Test-Path 'third_party/ComfyUI-Ideogram/.python-deps') {
    Copy-EngineTree third_party/ComfyUI-Ideogram "$Studio\third_party\ComfyUI-Ideogram" @("$PWD\third_party\ComfyUI-Ideogram\models","$PWD\third_party\ComfyUI-Ideogram\user","$PWD\third_party\ComfyUI-Ideogram\input","$PWD\third_party\ComfyUI-Ideogram\output","$PWD\third_party\ComfyUI-Ideogram\temp")
}
Copy-EngineTree $Direct $D3 @("$Direct\models")
Export-PythonRuntime backend\.venv-trellis "$Studio\mesh-python"
Export-PythonRuntime "$Direct\.runtime" "$D3\.runtime"
& "$Studio\mesh-python\python.exe" -B "$Studio\backend\trellis_worker.py" --check
if($LASTEXITCODE){throw 'Mesh check failed'}
if (Test-Path "$Studio\third_party\ComfyUI-Ideogram\.python-deps") {
    & "$Studio\mesh-python\python.exe" -B "$Studio\backend\ideogram_worker.py" --check
    if($LASTEXITCODE){throw 'Ideogram check failed'}
}
& "$D3\.runtime\python.exe" -B "$D3\worker.py" --help
if($LASTEXITCODE){throw 'Direct3D worker failed'}
Push-Location $D3
try {
    & .\.runtime\python.exe -B -s -c "import torch, trimesh, cudavoxelize; print('Direct3D',torch.__version__)"
    if($LASTEXITCODE){throw 'Direct3D dependencies failed'}
} finally { Pop-Location }
Copy-Item backend\.trellis-ready.json "$Studio\backend"
