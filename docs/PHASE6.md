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
