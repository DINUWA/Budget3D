# Windows PowerShell 5.1 or later. No changes to Studio, shortcuts or registry.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('Package','Before','Running')][string]$Step,
    [string]$Stage = $PSScriptRoot,
    [string]$Reports = (Join-Path $PSScriptRoot 'Reports')
)
$ErrorActionPreference = 'Stop'
$checks = [ordered]@{}
function Test-StudioCondition([string]$Name, [scriptblock]$Probe) {
    try {
        $value = & $Probe
        $checks[$Name] = ($value -is [bool] -and $value)
    }
    catch { $checks[$Name] = $false }
}
$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Budget3DStudioPreview'
$links = [ordered]@{
    Desktop = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'Budget3D Studio Preview.lnk'
    StartMenu = Join-Path ([Environment]::GetFolderPath('Programs')) 'Budget3D Studio Preview.lnk'
}
if ($Step -ne 'Package') {
    Test-StudioCondition 'Windows11x64' {
        $os = Get-CimInstance Win32_OperatingSystem
        $cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
        ($os.ProductType -eq 1 -and [int]$os.BuildNumber -ge 22000 -and
         [Environment]::Is64BitOperatingSystem -and $cpu.Architecture -eq 9)
    }
}
if ($Step -eq 'Before') {
    Test-StudioCondition 'NoPreviousRegistration' { !(Test-Path -LiteralPath $key) }
    foreach ($entry in $links.GetEnumerator()) {
        Test-StudioCondition ('NoPrevious' + $entry.Key) { !(Test-Path -LiteralPath $entry.Value) }
    }
    Test-StudioCondition 'NoPreviousDefaultApp' {
        !(Test-Path -LiteralPath (Join-Path $env:LOCALAPPDATA 'Programs\Budget3D Studio Preview\Budget3D Studio.exe'))
    }
}
if ($Step -ne 'Running') {
    Test-StudioCondition 'Phase8Installer' {
        (Get-FileHash -LiteralPath (Join-Path $Stage 'Budget3D-Preview.exe') -Algorithm SHA256).Hash -eq
            '164898A0CCF2B21E958D0F7C340E361D5BD8C0E78934D5E9B1325B2E8B1D5D76'
    }
    Test-StudioCondition 'RuntimeArchive' {
        $file = Get-Item -LiteralPath (Join-Path $Stage 'Studio.7z')
        ($file.Length -eq 8430717812 -and
         (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash -eq
            '73CAD29DDFBB9D63C4ADDA008E4D99B252B84940C4D082719DF32F35A81F34BC')
    }
} else {
    $registration = Get-ItemProperty -LiteralPath $key -ErrorAction SilentlyContinue
    $root = $registration.InstallLocation
    Test-StudioCondition 'WindowsApps' {
        ($registration.DisplayName -eq 'Budget3D Studio Preview' -and
         $root -match '^[A-Za-z]:\\' -and
         $registration.UninstallString -eq ('"' + $root + '\Uninstall.exe"'))
    }
    if ($checks.WindowsApps) {
        $exe = Join-Path $root 'Budget3D Studio.exe'
        foreach ($name in 'Budget3D Studio.exe','Uninstall.exe','.budget3d-preview','resources\app.asar','resources\studio\standalone.flag','resources\studio\python\python.exe') {
            Test-StudioCondition $name { Test-Path -LiteralPath (Join-Path $root $name) -PathType Leaf }
        }
        foreach ($entry in $links.GetEnumerator()) {
            Test-StudioCondition $entry.Key {
                if (!(Test-Path -LiteralPath $entry.Value -PathType Leaf)) { return $false }
                $shell = New-Object -ComObject WScript.Shell
                $shell.CreateShortcut($entry.Value).TargetPath -eq $exe
            }
        }
        Test-StudioCondition 'StudioWindow' {
            @(Get-Process -Name 'Budget3D Studio' | Where-Object { $_.Path -eq $exe -and $_.MainWindowHandle -ne 0 }).Count -gt 0
        }
        Test-StudioCondition 'PackagedBackend' {
            $listener = Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 8643 -State Listen
            (Get-Process -Id $listener.OwningProcess).Path -eq (Join-Path $root 'resources\studio\python\python.exe')
        }
        Test-StudioCondition 'BackendHealth' {
            if (!$checks.PackagedBackend) { return $false }
            $h = Invoke-RestMethod -Uri 'http://127.0.0.1:8643/api/health' -TimeoutSec 60 -MaximumRedirection 0
            ($h.ok -eq $true -and $h.repo_ok -eq $true)
        }
    }
}
$failed = @($checks.Keys | Where-Object { !$checks[$_] })
$result = [pscustomobject]@{
    step = $Step
    utc = [DateTime]::UtcNow.ToString('o')
    passed = ($failed.Count -eq 0)
    checks = $checks
}
$directory = [IO.Directory]::CreateDirectory($Reports)
$path = Join-Path $directory.FullName ("{0}-{1}.json" -f $Step,[guid]::NewGuid().ToString('N'))
$result | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $path -Encoding UTF8
Write-Host "Report saved to $path"
if ($failed.Count) { throw ("Failed checks: " + ($failed -join ', ')) }
$result
