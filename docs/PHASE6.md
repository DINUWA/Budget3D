# Phase 6 · Windows release preparation

## First milestone

Run the following from the repository root in PowerShell 7.

    ./scripts/test_release.ps1
    ./scripts/test_installer.ps1
    ./scripts/check_release.ps1 -Stage releases/phase5 -Preview

The preview check allows an unsigned installer. It reports the EXE hash for
comparison against separately approved build records and verifies the size
and SHA-256 of the Phase 2 archive used by the Phase 5 installer. It cannot
establish the origin of an unsigned EXE. Keep internal preview builds private.

For a signed build, supply the approved publisher certificate thumbprint from
an independent record. Omit the preview switch.

    ./scripts/check_release.ps1 -Stage $stage -PublisherThumbprint $approvedThumbprint

The default check requires Windows to report a valid Authenticode signature,
a matching signer and a timestamp certificate. A failed check throws.
The script only reads files. Run it against a finished, unchanged build.
Only distribute the two checked files after the remaining reviews.

## Remaining work

- Connect a publisher-controlled signing service or certificate and validate
  a timestamped installer on a clean Windows 11 machine. Signed success paths
  in the automated policy tests use simulated certificate data.
- Run the full clean-machine checks in [the installer guide](INSTALLER_PREVIEW.md)
  including model downloads, generation, repair and removal.
- Verify generation on physical GTX and supported Radeon hardware, including
  the [Radeon setup and fallback checks](PHASE5.md).
- Review redistribution permissions and notices for the app, engines, runtime
  dependencies and separately downloaded models before public distribution.

## Windows candidate workflow

Build from a clean source snapshot and the verified runtime base using
scripts/package_phase3.ps1. The packaging step copies production UI license
texts and indexes existing runtime notices. See [distribution review](REDISTRIBUTION.md).
An unsigned candidate stays internal. Use a fresh directory for each report.

    ./scripts/test_signing.ps1 -Stage $stage
    ./scripts/check_installation.ps1 -Installation $installedApp -ReportDirectory $newReport

The installation check uses the packaged interpreter, checks notice paths
and package metadata, verifies empty model storage and serves a small test
file on loopback for download, repair and removal. It creates an inventory in
packages.json. Review the license files even if metadata reports a license.

## Sign a reviewed installer

Run PowerShell 7 with the Windows SDK installed. Use a certificate with an
accessible private key in the selected Windows personal store. Supply the
independently approved SHA-256 of the unsigned EXE, certificate thumbprint
and the publisher's RFC 3161 server. Keep signing keys outside the repository.

    $options = @{
        Stage = $stage
        Destination = $newSignedFolder
        ApprovedInstallerSHA256 = $reviewedHash
        PublisherThumbprint = $approvedThumbprint
        TimestampServer = $approvedTimestampUrl
        Store = 'CurrentUser'
    }
    ./scripts/sign_release.ps1 @options -WhatIf
    ./scripts/sign_release.ps1 @options

The script checks the inputs, signs a new EXE copy, verifies the timestamped
signature with SignTool, copies Studio.7z and rechecks the pair. It does not
publish files or sign the inner executable or uninstaller. Discard incomplete
output on any error. Keep source and destination separate. The signed artifact
still requires clean Windows verification and distribution approval.

## Development host verification · 2026-12-13

- Verified the preview pair and all 22 embedded update files against the
  staged payload. The installer remains unsigned.
- Passed eight policy cases and four signing input rejection cases. The
  miniature NSIS fixture rejected corrupted data, installed, repaired and
  uninstalled while preserving a user file.
- Extracted the runtime archive into an isolated folder and applied the
  checked overlay. Verified 278 Python metadata files and 442 notice paths,
  empty-model health, four mesh runtime checks and loopback model download,
  repair and removal. This did not exercise a fresh OS or a signed installer.
- On the RTX 5070, ran the packaged sequential sampler with cached Turbo
  weights, avocado.webp, FP32, CPU encoding, budget 0.125 and seed 42.
  All attributes across 262144 PLY vertices were finite. Peak PyTorch
  allocation was 1870.3 MiB. No physical GTX or supported Radeon was present.

Public release remains pending the external checks listed above. The app
snapshot used for this preview excludes uncommitted Ideogram changes.
