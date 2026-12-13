# Windows PowerShell 5.1+. Use Studio's Python and a separate output per trial.
[CmdletBinding(DefaultParameterSetName='Trial')]
param(
    [Parameter(Mandatory, ParameterSetName='Trial')]
    [ValidateSet('gtx','radeon')][string]$Target,
    [Parameter(ParameterSetName='Trial')][string]$Models,
    [Parameter(ParameterSetName='Trial')][string]$Image,
    [Parameter(Mandatory, ParameterSetName='Review')][string]$GTXReport,
    [Parameter(Mandatory, ParameterSetName='Review')][string]$RadeonReport,
    [Parameter(ParameterSetName='Review')][switch]$VerifyOutputs,
    [string]$Installation,
    [string]$Destination
)
$ErrorActionPreference = 'Stop'
if (!$Installation) {
    $key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Budget3DStudioPreview'
    $Installation = (Get-ItemProperty -LiteralPath $key -ErrorAction SilentlyContinue).InstallLocation
    if (!$Installation) { $Installation = Join-Path $env:LOCALAPPDATA 'Programs\Budget3D Studio Preview' }
}
$studio = Join-Path $Installation 'resources\studio'
$python = Join-Path $studio 'python\python.exe'
if (!(Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Studio Python missing. Specify -Installation.' }
if (!$Destination) { $Destination = Join-Path $PSScriptRoot 'Results' }
$id = [guid]::NewGuid().ToString('N')
if ($PSCmdlet.ParameterSetName -eq 'Review') {
    $null = [IO.Directory]::CreateDirectory($Destination)
    $summary = Join-Path $Destination "review-$id.json"
    $options = @('--gtx',$GTXReport,'--radeon',$RadeonReport,'--output',$summary)
    if ($VerifyOutputs) { $options += '--verify-outputs' }
    & $python -I -B "$PSScriptRoot\review_gpu_trials.py" @options
    $code = $LASTEXITCODE
    if (Test-Path -LiteralPath $summary) { Write-Host "Summary saved to $summary" }
    if ($code) { throw 'GPU review incomplete. Check the reported results.' }
    return
}
if ([bool]$Models -ne [bool]$Image) { throw 'Provide both -Models and -Image for generation.' }
if (!(Test-Path -LiteralPath "$studio\backend\runtime_policy.py" -PathType Leaf)) {
    throw 'This backend lacks runtime_policy.py. Use the Phase 13 preview installation.'
}
$Target = $Target.ToLowerInvariant()
$folder = Join-Path $Destination "$Target-$id"
$options = @('--studio',$studio,'--target',$Target,'--output',$folder)
if ($Image) {
    if (!(Test-Path -LiteralPath $Models -PathType Container)) { throw 'Missing model folder.' }
    if (!(Test-Path -LiteralPath $Image -PathType Leaf)) { throw 'Missing input image.' }
    if (Get-Process -Name 'Budget3D Studio' -ErrorAction SilentlyContinue) { throw 'Close Studio before generation.' }
    $options += @('--image',$Image,'--models',$Models)
}
& $python -I -B "$PSScriptRoot\gpu_trial.py" @options
$code = $LASTEXITCODE
if (Test-Path -LiteralPath "$folder\gpu.json") { Write-Host "Report saved to $folder\gpu.json" }
if ($code) { throw "Trial did not pass for $Target." }
if (!$Image) { Write-Host 'Probe only. Generation was not tested.' }
