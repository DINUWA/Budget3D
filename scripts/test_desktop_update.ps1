param([string]$UnsignedPreview)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\..\frontend\electron\update.ps1"
$root = Join-Path ([IO.Path]::GetTempPath()) ("studio-update-test-" + [guid]::NewGuid().ToString('N'))
$stage = Join-Path $root 'stage'
New-Item -ItemType Directory "$root\resources",$stage | Out-Null
$live = "$root\resources\app.asar"
$candidate = "$stage\desktop.next"
Set-Content $live 'original'
Set-Content $candidate 'new'
Set-Content "$root\output.txt" 'keep'
Set-Content "$root\model.bin" 'keep'
$before = (Get-FileHash $live).Hash
$after = (Get-FileHash $candidate).Hash
try {
    Install-Desktop $root $stage $before ('0' * 64) { throw 'must not launch' }
    throw 'bad digest accepted'
} catch {
    if ($_.Exception.Message -ne 'Digest mismatch') { throw }
}
Assert-Digest $live $before
try {
    Install-Desktop $root $stage $before $after { throw 'simulated boot failure' }
    throw 'missing rollback'
} catch {
    if ($_.Exception.Message -ne 'simulated boot failure') { throw }
}
Assert-Digest $live $before
Assert-Digest $candidate $after
Install-Desktop $root $stage $before $after { Assert-Digest $live $after }
Assert-Digest "$stage\desktop.previous" $before
Assert-Digest $live $after
if ((Get-Content "$root\output.txt") -ne 'keep' -or (Get-Content "$root\model.bin") -ne 'keep') {
    throw 'Unexpected user data change'
}
if ($UnsignedPreview) {
    $setup = Join-Path $stage 'Budget3D-Preview.exe'
    Copy-Item -LiteralPath $UnsignedPreview -Destination $setup
    if ((Get-AuthenticodeSignature -LiteralPath $setup).Status -ne 'NotSigned') {
        throw 'Expected an unsigned fixture'
    }
    $env:STUDIO_ROOT = $root
    $env:STUDIO_STAGE = $stage
    $env:STUDIO_INSTALLER = (Get-FileHash $setup).Hash
    $env:STUDIO_BEFORE = $after
    $env:STUDIO_PUBLISHER = '1' * 40
    try {
        Start-DesktopUpdate
        throw 'Unexpected installer acceptance'
    } catch {
        if ($_.Exception.Message -ne 'Untrusted installer') { throw }
    }
    Assert-Digest $live $after
    Write-Output 'Unsigned preview rejected before execution'
}
Write-Output 'Digest refusal, boot rollback, desktop replacement and user files passed'
