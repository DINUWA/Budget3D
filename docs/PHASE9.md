# Phase 9 · Windows 11 acceptance kit

Use a disposable Windows 11 x64 machine and a standard user account. Keep the
unsigned Phase 8 final preview internal. Extract Budget3D-Windows-Test.zip to
a writable folder outside the installation. Keep the two original setup files
together. Open 64-bit Windows PowerShell 5.1 or later in the extracted kit.
The checks write local JSON reports. Setup, repair, launch and removal are
manual actions. No separate Python or Node installation is needed.

## Verify the download and test account

    $stage = 'D:\Setup'
    .\windows_acceptance.ps1 -Step Package -Stage $stage
    .\windows_acceptance.ps1 -Step Before -Stage $stage

Replace D:\Setup with the folder containing Budget3D-Preview.exe and Studio.7z.
Both checks compare SHA-256 against the Phase 8 final pair. Publisher signing
is separate. Before also checks Windows, CPU architecture, the current user's
Apps registration, default executable and both shortcuts. Stop if it fails.
Use a fresh machine instead of deleting a previous installation. A pass cannot
detect every unregistered custom location or prove the OS is new.

## Install and capture a baseline

Run Setup from the verified folder. Choose a short, empty, writable location.
Launch Studio from the desktop shortcut and wait for the backend. In the same
PowerShell session, read the registered path and create a disposable sample
with a unique name. Keep the kit, reports and sample in place for the trial.

    $key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Budget3DStudioPreview'
    $folder = Get-ItemPropertyValue -LiteralPath $key -Name InstallLocation
    $sample = Join-Path $folder ("trial-" + [guid]::NewGuid() + ".txt")
    New-Item -Path $sample -ItemType File -Value 'preserve this sample'
    $reports = Join-Path $PWD ([guid]::NewGuid().ToString())
    $trial = @{ Reports = $reports; PreserveFile = $sample }
    .\windows_acceptance.ps1 -Step Running @trial
    $baseline = (Get-ChildItem -LiteralPath $reports -Filter 'Running-*.json').FullName

Continue only after a pass. Running checks the registration, shortcut targets,
window and Python listener on port 8643. Only the packaged interpreter should
serve the local health request. Inventory checks all 91,676 managed paths for
file presence and verifies SHA-256 for the 23 overlay files. It does not hash
every installed runtime file. The optional PreserveFile check compares sample
content. Use the same sample on all three steps or omit it throughout.

## Repair and remove

Close Studio, rerun the verified installer for repair, then launch Studio
from the Start menu and wait for the backend. Verify the repaired state.

    .\windows_acceptance.ps1 -Step Repaired -Baseline $baseline @trial

Close Studio again. Uninstall Budget3D Studio Preview from Windows Settings
under Apps. Wait for removal to finish, then check the original location.

    .\windows_acceptance.ps1 -Step Removed -Installation $folder -Baseline $baseline @trial

Both checks require a successful Running report for the same build and path.
They assess the resulting state. Record the actual wizard actions separately.
Removed requires zero listed files, no uninstaller, no app or backend processes
from that location, no registration and no shortcuts. Empty directories, the
installation marker and user data can remain. Check the sample before manually
discarding it. Model weights stay under the in-app model manager.

Each run writes a unique report. A failed check throws after saving the report.
Review false entries in checks. Missing or mismatched kit manifests can cause
ManagedFiles to fail. Reports include path and sample digests, counts and check
results. They omit raw paths, sample contents and account names. Nothing is
uploaded.

## Build and test the kit

From the repository root in PowerShell 7 on Windows, use the Phase 8 build
inputs and a fresh destination. The ZIP excludes the installer and runtime.

    $payload = (Get-Item .\releases\phase7\Release\update-*\payload).FullName
    .\scripts\package_windows_acceptance.ps1 -Manifest .\releases\phase8\final-build\files.txt -Overlay $payload -Destination .\releases\phase9\Final
    .\scripts\test_windows_acceptance.ps1

The simulated tests cover registration, shortcut targets, process ownership,
health, baseline matching, damage, sample changes and removal failures.
A clean-machine trial with the original installer, GPU generation trials and
release signing remain separate requirements for public distribution.
