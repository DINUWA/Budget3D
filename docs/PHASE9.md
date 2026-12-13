# Phase 9 · Windows 11 acceptance kit

This first milestone checks the unsigned Phase 8 final preview. Extract the
kit to a writable folder beside Budget3D-Preview.exe and Studio.7z. Open
64-bit Windows PowerShell there. No separate Python or Node install is needed.
The checks write local JSON reports only. They never install or remove Studio.

## Check the download

    .\windows_acceptance.ps1 -Step Package

This checks both files against the hashes of the Phase 8 final pair. Use
-Stage 'D:\Folder containing setup' if the files are elsewhere. A different
build needs its own trusted hashes. A match does not establish a trusted
publisher signature. Keep the preview internal.

## Check a fresh test machine

    .\windows_acceptance.ps1 -Step Before

This also checks Windows version, x64 CPU, the current user's uninstall
registration, default app executable and desktop and Start menu shortcuts.
Existing items fail the preflight. Use a disposable clean Windows 11 machine
for this trial. A pass cannot prove a fresh OS or detect every unregistered
custom directory. Do not delete an existing installation for this test.

## After setup

Install through the wizard, start Studio from a shortcut and wait for its
backend to come online. Run the following in the same Windows account.

    .\windows_acceptance.ps1 -Step Running

This verifies the current user's Windows Apps registration, key files, both
shortcut targets, the Studio window and the Python process listening locally
on port 8643. It queries health only when that process matches the packaged
interpreter. Close Studio, rerun Setup for repair, reopen and repeat Running.

Each run saves a unique JSON in Reports. A failed check throws after writing
the report. Review failed names in the checks object. Reports exclude paths
to the user's installation, model folder, images and account details. No
reports are sent anywhere. Use -Reports to choose a different output folder.

## Scope

The Running checks have simulated integration tests in
scripts/test_windows_acceptance.ps1. Physical clean-machine sign-off,
post-uninstall verification, GPU generation, signing and distribution
approval remain separate. This kit does not change the Phase 8 installer.
