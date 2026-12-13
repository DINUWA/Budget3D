# Exercise policy decisions without a signing certificate or large test files.
$ErrorActionPreference = 'Stop'
$check = Join-Path $PSScriptRoot 'check_release.ps1'
$thumb = 'A' * 40
$expected = '73CAD29DDFBB9D63C4ADDA008E4D99B252B84940C4D082719DF32F35A81F34BC'
$package = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'package_phase3.ps1') -Raw
if (!$package.Contains($expected)) { throw 'Packaging and verification archive pins differ.' }

function Test-ReleasePolicy {
    param([string]$Case, [string]$ErrorText, [string]$Status = 'Valid',
          [long]$Size = 8430717812, [string]$Hash = $expected,
          [string]$Signer = $thumb, [bool]$Timestamp = $true, [switch]$Preview)
    function Get-Item {
        param($LiteralPath)
        [pscustomobject]@{ FullName=$LiteralPath; Length=$Size; PSIsContainer=$false }
    }
    function Get-AuthenticodeSignature {
        param($LiteralPath)
        [pscustomobject]@{ Status=$Status; SignerCertificate=@{Thumbprint=$Signer}; TimeStamperCertificate=$Timestamp }
    }
    function Get-FileHash {
        param($LiteralPath, $Algorithm)
        if ($Algorithm -ne 'SHA256') { throw 'Wrong hash algorithm' }
        @{Hash=$Hash}
    }
    $options = if ($Preview) { @{Preview=$true} } else { @{PublisherThumbprint=$thumb} }
    try {
        $report = & $check -Stage $PSScriptRoot @options
    } catch {
        if (!$ErrorText -or !$_.Exception.Message.Contains($ErrorText)) { throw }
        Write-Host "Passed $Case"
        return
    }
    if ($ErrorText -or $report.ArchiveSHA256 -ne $expected -or ($report.Mode -eq 'Preview') -ne [bool]$Preview) {
        throw "Unexpected acceptance or report for $Case"
    }
    Write-Host "Passed $Case"
}
Test-ReleasePolicy 'signed release'
Test-ReleasePolicy 'unsigned preview' -Status NotSigned -Preview
Test-ReleasePolicy 'unsigned release' 'Unsigned installer' -Status NotSigned
Test-ReleasePolicy 'tampered preview' 'Invalid installer signature' -Status HashMismatch -Preview
Test-ReleasePolicy 'publisher mismatch' 'Unexpected installer publisher' -Signer ('B' * 40)
Test-ReleasePolicy 'missing timestamp' 'timestamp is missing' -Timestamp $false
Test-ReleasePolicy 'truncated archive' 'size' -Size 10
Test-ReleasePolicy 'modified archive' 'SHA-256 mismatch' -Hash ('F' * 64)
