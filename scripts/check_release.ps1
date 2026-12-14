# Verify the two-file Windows preview. Never sign or modify the input files.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Stage,
    [switch]$Preview,
    [ValidatePattern('^[0-9a-fA-F]{40}$')][string]$PublisherThumbprint
)
$ErrorActionPreference = 'Stop'
if (!$Preview -and !$PublisherThumbprint) { throw 'A trusted publisher thumbprint is required for release checks.' }
$directory = (Get-Item -LiteralPath $Stage).FullName
$installer = Get-Item -LiteralPath (Join-Path $directory 'Budget3D-Preview.exe')
$archive = Get-Item -LiteralPath (Join-Path $directory 'Studio.7z')
if ($installer.PSIsContainer -or !$installer.Length) { throw 'Invalid installer file.' }
$signature = Get-AuthenticodeSignature -LiteralPath $installer.FullName
if ($signature.Status -eq 'NotSigned') {
    if (!$Preview -or $PublisherThumbprint) { throw 'Unsigned installer rejected.' }
} else {
    if ($signature.Status -ne 'Valid') { throw "Invalid installer signature ($($signature.Status))." }
    if ($PublisherThumbprint -and $signature.SignerCertificate.Thumbprint -ne $PublisherThumbprint) {
        throw 'Unexpected installer publisher.'
    }
    if (!$Preview -and !$signature.TimeStamperCertificate) { throw 'Installer timestamp is missing.' }
}
$expected = '73CAD29DDFBB9D63C4ADDA008E4D99B252B84940C4D082719DF32F35A81F34BC'
if ($archive.PSIsContainer -or $archive.Length -ne 8430717812) { throw 'Unexpected Studio.7z size.' }
$digest = (Get-FileHash -LiteralPath $archive.FullName -Algorithm SHA256).Hash
if ($digest -ne $expected) { throw 'Studio.7z SHA-256 mismatch.' }
[pscustomobject]@{
    Mode = if ($Preview) { 'Preview' } else { 'Release' }
    Signature = $signature.Status.ToString()
    PublisherThumbprint = $signature.SignerCertificate.Thumbprint
    TimestampPresent = [bool]$signature.TimeStamperCertificate
    InstallerSHA256 = (Get-FileHash -LiteralPath $installer.FullName -Algorithm SHA256).Hash
    ArchiveSHA256 = $digest
    ArchiveBytes = $archive.Length
}
