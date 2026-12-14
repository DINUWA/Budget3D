# Loaded by the main process. All paths derive from the current installation
# and a unique staging directory. Never run the normal setup flow here.
$ErrorActionPreference = 'Stop'
function Assert-Digest($File, $Expected) {
    if ($Expected -notmatch '^[0-9a-f]{64}$' -or
        (Get-FileHash -LiteralPath $File -Algorithm SHA256).Hash -ne $Expected) {
        throw 'Digest mismatch'
    }
}

function Install-Desktop($Root, $Stage, $Before, $After, $Launch) {
    $live = Join-Path $Root 'resources\app.asar'
    $candidate = Join-Path $Stage 'desktop.next'
    $backup = Join-Path $Stage 'desktop.previous'
    Assert-Digest $live $Before
    Assert-Digest $candidate $After
    [IO.File]::Replace($candidate, $live, $backup)
    try {
        Assert-Digest $live $After
        & $Launch
    } catch {
        Assert-Digest $backup $Before
        [IO.File]::Replace($backup, $live, $candidate)
        throw
    }
}

function Start-DesktopUpdate {
    $root = $env:STUDIO_ROOT
    $stage = $env:STUDIO_STAGE
    $setup = Join-Path $stage 'Budget3D-Preview.exe'
    $app = Join-Path $root 'Budget3D Studio.exe'
    $live = Join-Path $root 'resources\app.asar'
    $next = Join-Path $stage 'desktop.next'
    $receipt = Join-Path $stage 'ready'
    Assert-Digest $live $env:STUDIO_BEFORE
    Assert-Digest $setup $env:STUDIO_INSTALLER
    $signature = Get-AuthenticodeSignature -LiteralPath $setup
    if ($signature.Status -ne 'Valid' -or !$signature.TimeStamperCertificate -or
        !$env:STUDIO_PUBLISHER -or $signature.SignerCertificate.Thumbprint -ne $env:STUDIO_PUBLISHER) {
        throw 'Untrusted installer'
    }
    $extract = Start-Process -FilePath $setup -ArgumentList '/S /STUDIOASAR' -WindowStyle Hidden -Wait -PassThru
    if ($extract.ExitCode) { throw 'Desktop extraction failed' }
    Assert-Digest $next $env:STUDIO_AFTER
    $parent = Get-Process -Id ([int]$env:STUDIO_PARENT)
    if ($parent.Path -ne $app) { throw 'Unexpected Studio process' }
    Write-Output 'STAGED'
    if (!$parent.WaitForExit(60000)) { throw 'Studio is still running' }
    try {
        Install-Desktop $root $stage $env:STUDIO_BEFORE $env:STUDIO_AFTER {
            $env:STUDIO_BOOT = Split-Path $stage -Leaf
            $child = Start-Process -FilePath $app -WorkingDirectory $root -PassThru
            for ($i=0; $i -lt 240; $i++) {
                if ($child.HasExited) { throw 'Startup failed' }
                if (Test-Path -LiteralPath $receipt -PathType Leaf) { return }
                Start-Sleep -Seconds 1
            }
            $child.CloseMainWindow() | Out-Null
            if (!$child.WaitForExit(15000)) { throw 'Close Studio before recovery' }
            throw 'Startup timed out'
        }
    } catch {
        $env:STUDIO_BOOT = ''
        Assert-Digest $live $env:STUDIO_BEFORE
        Start-Process -FilePath $app -WorkingDirectory $root
        throw
    }
}
