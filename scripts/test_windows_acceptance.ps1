# Run the acceptance checks against simulated Windows integration states.
$ErrorActionPreference = 'Stop'
$tool = Join-Path $PSScriptRoot 'windows_acceptance.ps1'
$out = Join-Path $PSScriptRoot ("..\releases\phase9\fixture-" + [guid]::NewGuid().ToString('N'))
$install = 'D:\Test User\Studio'
function Get-CimInstance { @{ ProductType=1; BuildNumber=22631; Architecture=9 } }
function Get-ItemProperty {
    if ($case -eq 'unregistered') { return }
    @{ DisplayName='Budget3D Studio Preview'; InstallLocation=$install; UninstallString='"' + $install + '\Uninstall.exe"' }
}
function Test-Path { return $true }
function New-Object {
    $shell = [pscustomobject]@{}
    $shell | Add-Member ScriptMethod CreateShortcut {
        param($path)
        if ($case -eq 'bad-link') { return @{TargetPath='D:\Unrelated.exe'} }
        return @{TargetPath="$install\Budget3D Studio.exe"}
    }
    $shell
}
function Get-NetTCPConnection { @{ OwningProcess=1234 } }
function Get-Process {
    param($Id,$Name)
    if ($Name) { return @{Path="$install\Budget3D Studio.exe";MainWindowHandle=1} }
    if ($case -eq 'wrong-process') { return @{Path='D:\Other\python.exe'} }
    @{Path="$install\resources\studio\python\python.exe"}
}
function Invoke-RestMethod {
    if ($case -eq 'wrong-process') { $script:unexpectedRequest=$true }
    @{ok=$true;repo_ok=($case -ne 'no-repo')}
}
$unexpectedRequest=$false
foreach ($case in 'valid','unregistered','bad-link','wrong-process','no-repo') {
    $dir = Join-Path $out $case
    $rejected=$false
    try { & $tool -Step Running -Reports $dir | Out-Null }
    catch {
        if ($_.Exception.Message -notlike 'Failed checks:*') { throw }
        $rejected=$true
    }
    $json = Get-Content -LiteralPath (Get-ChildItem -LiteralPath $dir -Filter '*.json').FullName -Raw
    $report = $json | ConvertFrom-Json
    if ($json.Contains('Test User') -or $unexpectedRequest -or $report.passed -ne ($case -eq 'valid') -or $rejected -eq $report.passed) {
        throw "Unexpected acceptance result for $case"
    }
    Write-Host "Passed $case"
}
