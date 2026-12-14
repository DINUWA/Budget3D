# Phase 9 verification

The [acceptance kit](PHASE9.md) was exercised on the Windows 11 development
host. This run does not qualify as clean-machine sign-off.

| Check | Observation |
| --- | --- |
| Simulated integration tests | 15 passed in Windows PowerShell 5.1 and 15 in PowerShell 7 |
| Extracted ZIP, Package | The original Phase 8 final installer and Studio.7z matched both pinned SHA-256 values |
| Extracted ZIP, Before | Correctly rejected the existing default executable and both shortcuts |
| Isolated install | 91,676 listed files present, all 23 overlay hashes matched |
| Damage detection | Changing Frontend-Licenses.txt produced one overlay mismatch |
| Repair | Kept the original custom path despite a conflicting destination, restored the notice, matched all 23 hashes and retained the sample |
| Removal | Zero listed files, no uninstaller, test shortcuts, registration or running Studio processes. The sample digest was unchanged |

The full lifecycle trial used the original archive and overlay, with a silent
test build of Setup. Registration went to an isolated HKCU test key and
shortcuts went to private directories. The checks used those same locations.
The original desktop installation was left in place.

The first Running report failed StudioWindow and BackendHealth. The test
process ran hidden, so the normal visible window handle was unavailable.
After the backend was ready, a lab-only check matched the hidden window title
to the installed process. Both initial launch and relaunch after repair passed
that check and the packaged listener and health checks. The distributed kit
still requires a visible Studio window. The kit ZIP SHA-256 for this run was
`DD2CD45DE901E98A84EC4ACCE746BDA6FF3C9C433D620695166F7A8385E6501F`.

Before public release, run the original wizard and the unmodified kit on a
clean Windows 11 x64 system, including both real shortcuts, visible UI and
removal from Windows Settings. Signing and physical GPU trials remain separate.
