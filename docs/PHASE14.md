# Phase 14 · Windows release testing

The first target is the internal unsigned Phase 13 preview from commit
965bee6. The release remains on hold. Windows package checks passed on the
development PC. Simulated lifecycle checks and GPU report tests do not count
as clean-machine or physical GPU evidence. Use the original Phase 8 kit for
historical Phase 8 trials. Reports cannot be mixed between builds.

## Verify the package

Extract Budget3D-Phase13-Windows-Test.zip to a writable folder outside the
installation on a fresh Windows 11 x64 test PC. In 64-bit Windows PowerShell,
run these commands from the kit. Adjust the setup folder as needed.

    $stage = 'D:\Setup'
    .\windows_acceptance.ps1 -Step Package -Stage $stage
    .\windows_acceptance.ps1 -Step Before -Stage $stage

Both steps verify Budget3D-Preview.exe and Studio.7z against the pinned
hashes in PHASE13.md. Before also checks for previous registration,
shortcuts and a default app. If it fails, stop and use a clean test account.
Do not remove an existing installation to force a pass.

## Install, repair and remove

Run the verified installer as a standard user. Choose a short empty folder.
Launch the desktop shortcut and check language selection and GPU status.
Confirm no model starts downloading during setup. In General, expect
Preview and disabled update checks. Keep this PowerShell session open.

    $key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Budget3DStudioPreview'
    $folder = Get-ItemPropertyValue -LiteralPath $key -Name InstallLocation
    $sample = Join-Path $folder ("trial-" + [guid]::NewGuid() + ".txt")
    New-Item -Path $sample -ItemType File -Value 'preserve this sample'
    $reports = Join-Path $PWD ([guid]::NewGuid().ToString())
    $trial = @{ Reports = $reports; PreserveFile = $sample }
    .\windows_acceptance.ps1 -Step Running @trial
    $baseline = (Get-ChildItem -LiteralPath $reports -Filter 'Running-*.json').FullName

Running checks the Apps entry, version and size, shortcut targets, active
window, packaged backend and local health endpoint. Inventory counts 91,677
managed files and checks SHA-256 for the 24 overlay files. Continue only
after a pass. Close Studio, run Setup again to repair, reopen Studio from
the Start menu and run the repaired check.

    .\windows_acceptance.ps1 -Step Repaired -Baseline $baseline @trial

Complete any GPU trials before uninstalling. Close Studio and uninstall
through Windows Apps. Check for residual managed files, shortcuts and
processes and verify that the disposable sample survived.

    .\windows_acceptance.ps1 -Step Removed -Installation $folder -Baseline $baseline @trial

## Physical generation trials

Use the matching physical adapter on each computer. For Radeon, configure
the supported ROCm runtime first. Install Idol-Turbo through Model Management.
Close Studio. Set $models to the model storage root and $image to an approved
test image. Run the corresponding command on each system.

    .\windows_gpu_trial.ps1 -Target gtx -Models $models -Image $image
    .\windows_gpu_trial.ps1 -Target radeon -Models $models -Image $image

Keep each complete trial folder with outputs/trial.ply. On a PC with this
preview installed, set $gtx and $radeon to the respective gpu.json paths.

    .\windows_gpu_trial.ps1 -GTXReport $gtx -RadeonReport $radeon -VerifyOutputs

This checks the three backend hashes, generation status, device and output
integrity. A probe alone cannot establish generation support. Review the
rendered output separately. Keep trial images and results local.

## Review the trial evidence

Copy exactly one JSON report per step into a separate evidence folder.
Include Package, Before, Running, Repaired and Removed. Use one test machine
and the same preserved sample for the lifecycle. Keep both GPU report folders
intact. On the review PC, run this from the extracted kit with $python set to
Studio's resources\studio\python\python.exe. Set $evidence to the report
folder and $summary to a new JSON path.

    & $python -I -B .\review_preview.py --reports $evidence --gtx $gtx --radeon $radeon --output $summary

The reviewer checks build, order, baseline hashes, file counts and real PLY
outputs. Missing, ambiguous or inconsistent evidence returns exit code 1.
The reports are local observations. They do not authenticate the tester or
prove the machine was clean. Review the machine and test records separately.
Even a complete set only covers this internal preview.

## Release decision

Outstanding evidence includes the clean Windows lifecycle, physical GTX
and Radeon generation, publisher signing, live upgrade and rollback between
signed builds, and commercial distribution review including comfy-aimdo.
A signed release changes the installer digest and requires its own test
profile. The preview kit cannot authorize publication.
