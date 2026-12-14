param([Parameter(Mandatory)][string]$Stage)
$ErrorActionPreference = 'Stop'
$script = Join-Path $PSScriptRoot 'sign_release.ps1'
$digest = (Get-FileHash -LiteralPath (Join-Path $Stage 'Budget3D-Preview.exe') -Algorithm SHA256).Hash
$output = Join-Path $Stage "test-sign-$([guid]::NewGuid().ToString('N'))"
$options = @{
    Stage=$Stage; Destination=$output; ApprovedInstallerSHA256=$digest
    PublisherThumbprint=('0' * 40); TimestampServer='https://invalid.example'; WhatIf=$true
}
function Test-Rejection($Key, $Value, $Reason) {
    $request = $options.Clone()
    $request[$Key] = $Value
    try {
        & $script @request
    } catch {
        if (!$_.Exception.Message.Contains($Reason)) { throw }
        Write-Host "Rejected $Key"
        return
    }
    throw "Accepted unexpected $Key"
}
Test-Rejection 'TimestampServer' 'file:///test' 'RFC 3161'
Test-Rejection 'Destination' $Stage 'new signing destination'
Test-Rejection 'ApprovedInstallerSHA256' ('0' * 64) 'approved digest'
Test-Rejection 'PublisherThumbprint' ('0' * 40) 'No matching current code signing certificate'
if (Test-Path -LiteralPath $output) { throw 'Signing preflight created an output.' }
