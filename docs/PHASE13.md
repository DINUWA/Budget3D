# Phase 13 · Licensing and desktop updates

## Preview behavior

The standalone build shows version, license and update status in Settings >
General in English and Sinhala. Without publisher settings the app remains
usable offline, reports Preview and makes no update requests. The unsigned
preview is for internal testing. See REDISTRIBUTION.md for outstanding
third-party review.

## Publisher workflow

Use a protected directory outside the checkout for the issuer. The keys
command creates two separate Ed25519 pairs in a new directory. PKCS8 files
are unencrypted private keys. Restrict access to the issuer account and
keep a secure backup. Never put them in the installer, web root or Git.
The examples use PowerShell variables for operator-supplied paths and values.

    node scripts/publisher.cjs keys $protectedDirectory
    node scripts/publisher.cjs config "$keys/license-spki.pem" $config "$keys/update-spki.pem" $feed $thumbprint required
    ./scripts/package_phase3.ps1 -Stage $stage -PublisherConfig $config
    node scripts/publisher.cjs license "$keys/license-pkcs8.pem" $licenseFile $utcExpiry

Use the new directory printed by keys as $keys. Use a new output file for
each command. The feed is the HTTPS URL of latest.json. The thumbprint is
the 40-digit Windows signing certificate fingerprint. Use ISO UTC dates
ending in Z for expiry. Use optional instead of required to allow launch
without activation. Build configuration contains only public material.
Set the application version before building each new release.

Required mode checks validity before starting the backend on every launch.
Cancel closes Studio. Settings > General > Activate or renew opens the
native file picker. An invalid, expired or shorter-lived license leaves a
valid license in place. Renewal uses a newly issued file. The signed file
is stored as license.json in Electron userData. This is a transferable
offline license using the local clock. There is no account, hardware binding,
online revocation or mid-session termination.

## Release feed

Sign the approved installer via scripts/sign_release.ps1. Keep the matching
Studio.7z beside it for the release checks. The issuer uses check_release.ps1
to verify the timestamp, publisher and archive before writing the feed.

    node scripts/publisher.cjs update "$keys/update-pkcs8.pem" $latest $utcExpiry $signedStage $thumbprint $previousAsar $nextAsar

Use the exact app.asar files from the previous and next packages. Passing
a previous ASAR asserts that the backend, dependencies, runtime, license
policy and notices are compatible. If anything outside app.asar must
change, pass the literal full instead of $previousAsar. This offers a
manual full installation. Publish the signed Budget3D-Preview.exe under
<version>/ beside latest.json on the HTTPS host, then publish latest.json.
The publisher is responsible for hosting and availability. No managed
server or customer database is required.

Studio checks on startup and caches responses for 15 minutes. General can
refresh manually. The main process accepts no renderer-provided URLs, keys
or file paths. It verifies the signed Windows notice, date, newer numeric
version, exact current desktop hash and compatible runtime digest. Feed
and installer requests reject redirects and omit credentials.

After user confirmation, Studio downloads at most 128 MiB from the feed
origin into a unique directory on the installation volume. It checks SHA-256,
Windows Authenticode, timestamp and pinned publisher. The /S /STUDIOASAR
installer path only extracts desktop.next. The helper verifies the extracted
hash and waits for Studio to exit before replacing resources/app.asar.
The existing 8.43 GB runtime archive is not downloaded during a desktop
update. No model or output directory is moved.

The helper waits up to four minutes for backend readiness and a rendered
workspace. Failed startup rolls the desktop back and restarts the previous
version. Downloads interrupted before replacement can be retried. After
power loss or a locked app, close Studio and use the previous verified
installer to repair if necessary. A successful swap retains desktop.previous
in the installation's .studio-update-* directory. These directories can
accumulate and are outside the installer manifest. Windows Apps metadata
continues to describe the base installer.

## Signed data

Envelopes contain payload and signature as standard padded base64. Sign the
decoded UTF-8 bytes with Ed25519. The limit is 16 KiB. Records have schema 1,
product io.budgetany.studio, kind license or update, issued and expires as
Unix seconds with an exclusive expiry. Licenses have a random ID. Updates
include platform win32-x64, version, installerSHA256 and archiveSHA256.
Desktop updates add mode desktop-v1, previousSHA256 and desktopSHA256.

## Verification

Run the following checks and the Electron tests in PHASE12.md.

    node --test frontend/tests/*.test.cjs
    ./scripts/test_installer.ps1
    powershell.exe -NoProfile -File scripts/test_desktop_update.ps1 -UnsignedPreview $previewExe

The tests use temporary keys, synthetic HTTP responses, isolated installer
fixtures and simulated startup failure. A production certificate, real feed
and two signed builds are still needed to test a live upgrade on Windows.

The internal build passed all 12 Node tests, both Electron runs, installer
fixture checks, desktop replacement and simulated rollback. Both embedded
copies of the desktop matched the packaged ASAR. The helper rejected the
unsigned preview before execution. The preview integrity check returned

    Budget3D-Preview.exe  2D0285C6393974FF2CD212AEBC769E880A4182175E081ECF11FB02D5618CB57C
    Studio.7z             73CAD29DDFBB9D63C4ADDA008E4D99B252B84940C4D082719DF32F35A81F34BC
