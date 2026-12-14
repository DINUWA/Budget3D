# Run the acceptance checks against simulated Windows integration states.
$ErrorActionPreference = 'Stop'
$out = Join-Path $PSScriptRoot ("..\releases\phase14\fixture-" + [guid]::NewGuid().ToString('N'))
$null = [IO.Directory]::CreateDirectory($out)
$tool = Join-Path $out 'windows_acceptance.ps1'
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'windows_acceptance.ps1') -Destination $tool
@'
param($Root,[switch]$Removed)
$expected = if ($Removed) { 0 } else { 91677 }
[pscustomobject]@{
    managedFilesPresent = if ($case -eq 'residual') { 1 } else { $expected }
    managedFilesExpected = $expected
    changedOverlayFiles = if ($case -eq 'damaged') { 1 } else { 0 }
}
'@ | Set-Content -LiteralPath (Join-Path $out 'windows_inventory.ps1')
# No setup pair in the fixture. The default Reports path must still work.
try { & $tool -Step Package | Out-Null }
catch { if ($_.Exception.Message -notlike 'Failed checks:*') { throw } }
$missing = Get-Content -LiteralPath (Get-ChildItem "$out\Reports\Package-*.json").FullName -Raw | ConvertFrom-Json
if ($missing.passed -ne $false -or $missing.checks.Phase13Installer -ne $false -or $missing.checks.RuntimeArchive -ne $false) {
    throw 'Missing setup pair was accepted'
}
Write-Host 'Passed missing package'
$install = 'D:\Test User\Studio'
function Get-CimInstance { @{ ProductType=1; BuildNumber=22631; Architecture=9 } }
function Get-ItemProperty {
    if ($case -eq 'unregistered') { return }
    @{ DisplayName='Budget3D Studio Preview'; DisplayVersion='0.1.0 Preview'; EstimatedSize=19127347; InstallLocation=$install; UninstallString='"' + $install + '\Uninstall.exe"' }
}
function Test-Path {
    param($LiteralPath)
    if ($case -eq 'shortcut-remains') { return $LiteralPath.EndsWith('.lnk') }
    return $case -notin 'removed','residual','wrong-root','no-baseline','process-remains'
}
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
    if (!$Name -and !$Id -and $case -ne 'process-remains') { return }
    if ($Name) { return @{Path="$install\Budget3D Studio.exe";MainWindowHandle=1} }
    if ($case -eq 'wrong-process') { return @{Path='D:\Other\python.exe'} }
    @{Path="$install\resources\studio\python\python.exe"}
}
function Invoke-RestMethod {
    if ($case -eq 'wrong-process') { $script:unexpectedRequest=$true }
    @{ok=$true;repo_ok=($case -ne 'no-repo')}
}
$sample = Join-Path $out 'sample.txt'
Set-Content -LiteralPath $sample 'original'
$unexpectedRequest=$false
foreach ($case in 'valid','unregistered','bad-link','wrong-process','no-repo') {
    $dir = Join-Path $out $case
    $rejected=$false
    try { & $tool -Step Running -Reports $dir -PreserveFile $sample | Out-Null }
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
$baseline = (Get-ChildItem (Join-Path $out 'valid') -Filter 'Running*.json').FullName
$cases = @{
    'wrong-build'='MatchingBaseline'; repaired=''; damaged='OverlayIntegrity'; changed='SamplePreserved'
    removed=''; residual='ManagedFiles'; 'wrong-root'='MatchingBaseline'
    'no-baseline'='MatchingBaseline'; 'shortcut-remains'='DesktopRemoved'
    'process-remains'='ProcessesStopped'
}
foreach ($case in $cases.Keys) {
    $dir = Join-Path $out $case
    $step = if ($case -in 'repaired','damaged','changed') { 'Repaired' } else { 'Removed' }
    $options = @{Step=$step; Reports=$dir; PreserveFile=$sample; Installation=$install; Baseline=$baseline}
    if ($case -eq 'wrong-build') {
        $options.Baseline = Join-Path $out 'old.json'
        $old = Get-Content -LiteralPath $baseline -Raw | ConvertFrom-Json
        $old.build = 'phase8-final'
        $old | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $options.Baseline
    }
    if ($case -eq 'wrong-root') { $options.Installation = 'D:\Different' }
    if ($case -eq 'no-baseline') { $options.Remove('Baseline') }
    if ($case -eq 'changed') { Set-Content -LiteralPath $sample 'changed' }
    $rejected=$false
    try { & $tool @options | Out-Null }
    catch {
        if ($_.Exception.Message -notlike 'Failed checks:*') { throw }
        $rejected=$true
    } finally { Set-Content -LiteralPath $sample 'original' }
    $report = Get-Content -LiteralPath (Get-ChildItem -LiteralPath $dir -Filter '*.json').FullName -Raw | ConvertFrom-Json
    $reason=$cases[$case]
    if ($rejected -ne [bool]$reason -or $report.passed -eq $rejected -or ($reason -and $report.checks.$reason -ne $false)) {
        throw "Unexpected lifecycle result for $case"
    }
    Write-Host "Passed $case"
}
