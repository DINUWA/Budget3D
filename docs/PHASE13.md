# Phase 13 · Licensing and updates

## First milestone

The standalone Windows build shows its version, license and update status
under Settings > General. The preview has no publisher keys or feed configured.
It stays usable offline and makes no update requests. The existing Phase 12
installer has not been rebuilt.

The Electron main process reads license.json from the app userData folder.
With a configured feed, opening General checks for updates automatically.
Checks share a result for 15 minutes within the process. The renderer cannot
supply a key, file path or feed URL. It receives only status, version and
license expiry. Network failure leaves the workspace usable.

## Signed data format

Both envelopes are JSON with payload and signature fields in standard padded
base64. Sign the decoded UTF-8 payload bytes with Ed25519. The maximum envelope
size is 16 KiB. Configure separate SPKI PEM public keys in the main process
for licenses and updates. Keep signing keys outside the app and repository.

- Both payloads use schema 1, product io.budgetany.studio, kind, issued and
  expires. Times are integer Unix seconds. Expiry is exclusive.
- A license uses kind license. Valid means the signature, scope and local
  time checks passed. This prototype does not enforce access or bind a
  license to a customer or machine.
- A release uses kind update, platform win32-x64, a three-part numeric version,
  installerSHA256 and archiveSHA256. The client checks the signed metadata
  and digest formats only. The HTTPS request omits credentials and rejects
  redirects. It never follows an installer link or launches an executable.

## Verification

Run `node --test frontend/tests/*.test.cjs` from the repository root.
Tests use temporary keys, files and simulated responses. Build the renderer
and run the first_run.cjs and gpu_check.cjs Electron tests as in Phase 12.
The first-run test exercises an available update with a simulated IPC reply.

## Remaining work

Decide the license terms, issuance, import, renewal and offline behavior.
Provision publisher keys and an approved HTTPS feed, then test a staged
release. Before enabling automatic installation, verify downloaded bytes
against both signed hashes and apply the Windows publisher and timestamp
checks in scripts/check_release.ps1. Test recovery, interrupted updates and
preservation of models and outputs. Third-party redistribution review is
tracked separately in REDISTRIBUTION.md.
