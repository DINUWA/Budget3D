# Sign an approved build in a new directory. No private key files or passwords.
[CmdletBinding(SupportsShouldProcess)]
param(
    [Parameter(Mandatory)][string]$Stage,
    [Parameter(Mandatory)][string]$Destination,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-fA-F]{64}$')][string]$ApprovedInstallerSHA256,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-fA-F]{40}$')][string]$PublisherThumbprint,
    [Parameter(Mandatory)][uri]$TimestampServer,
    [ValidateSet('CurrentUser','LocalMachine')][string]$Store = 'CurrentUser'
)
$ErrorActionPreference = 'Stop'
if (!$TimestampServer.IsAbsoluteUri -or $TimestampServer.Scheme -notin 'http','https' -or $TimestampServer.UserInfo) {
    throw 'Expected an HTTP or HTTPS RFC 3161 server URL without credentials.'
}
if (Test-Path -LiteralPath $Destination) { throw 'Choose a new signing destination.' }
$source = (Get-Item -LiteralPath $Stage).FullName
$exe = Join-Path $source 'Budget3D-Preview.exe'
if ((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ne $ApprovedInstallerSHA256) {
    throw 'Installer differs from the approved digest.'
}
$cert = Get-ChildItem "Cert:\$Store\My" -CodeSigningCert |
    Where-Object { $_.Thumbprint -eq $PublisherThumbprint -and $_.HasPrivateKey }
if (!$cert -or $cert.NotBefore -gt (Get-Date) -or $cert.NotAfter -le (Get-Date)) {
    throw 'No matching current code signing certificate with private key.'
}
$tool = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\signtool.exe" |
    Sort-Object { $_.VersionInfo.FileVersionRaw } -Descending | Select-Object -First 1
if (!$tool) { throw 'Windows SDK SignTool was not found.' }
$check = Join-Path $PSScriptRoot 'check_release.ps1'
$report = & $check -Stage $source -Preview
if ($report.Signature -ne 'NotSigned') { throw 'Expected an unsigned input.' }
if (!$PSCmdlet.ShouldProcess($Destination, "Sign installer with $PublisherThumbprint")) { return }
$output = (New-Item -ItemType Directory -Path $Destination).FullName
$copy = Join-Path $output 'Budget3D-Preview.exe'
Copy-Item -LiteralPath $exe -Destination $copy
if ((Get-FileHash -LiteralPath $copy -Algorithm SHA256).Hash -ne $ApprovedInstallerSHA256) {
    throw 'Copied installer differs from the approved digest.'
}
$flags = @('sign','/sha1',$PublisherThumbprint,'/fd','SHA256','/tr',$TimestampServer.AbsoluteUri,'/td','SHA256')
if ($Store -eq 'LocalMachine') { $flags += '/sm' }
& $tool.FullName @flags $copy | Out-Host
if ($LASTEXITCODE) { throw 'Installer signing failed.' }
& $tool.FullName verify /pa /all /tw $copy | Out-Host
if ($LASTEXITCODE) { throw 'SignTool verification failed.' }
Copy-Item -LiteralPath (Join-Path $source 'Studio.7z') -Destination $output
& $check -Stage $output -PublisherThumbprint $PublisherThumbprint
