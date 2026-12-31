Unicode true
RequestExecutionLevel user
!include "MUI2.nsh"
!include "TextFunc.nsh"
!include "FileFunc.nsh"
!ifndef PAYLOAD_KB
  !error "Calculate PAYLOAD_KB with offline_manifest.py"
!endif
Var RepairDir
!ifdef TEST
  !ifdef TEST_ID
    !define KEY "Software\Budget3DStudioTests\${TEST_ID}"
  !endif
!else
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Budget3DStudio"
!endif

!macro SetupFailure CODE TEXT
  DetailPrint "${TEXT}"
  MessageBox MB_OK|MB_ICONSTOP "${TEXT}" /SD IDOK
  SetErrorLevel ${CODE}
  Abort
!macroend

!macro CheckStudioClosed
  ; Stop before modifying files if an installed executable is still in use.
  IfFileExists "$INSTDIR\Budget3D Studio.exe" 0 notLocked
  System::Call 'kernel32::CreateFileW(w "$INSTDIR\Budget3D Studio.exe", i 0x40000000, i 0, p 0, i 3, i 0, p 0) p .r0'
  StrCmp $0 -1 locked
  System::Call 'kernel32::CloseHandle(p r0)'
  Goto notLocked
locked:
  !insertmacro SetupFailure 14 "Studio is running or cannot be modified. Close Studio and check write access before retrying."
notLocked:
!macroend


Var HasModels
Var RequiredKB
Var PackageText
!macro VerifyPayload NAME HASH CODE
  DetailPrint "Verifying ${NAME} (SHA-256). Large files can take several minutes..."
  System::Call 'Kernel32::SetEnvironmentVariable(t "STUDIO_PAYLOAD", t "$EXEDIR\${NAME}")'
  nsExec::ExecToLog '"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "$$ErrorActionPreference = $\'Stop$\'; $$stream = [IO.File]::OpenRead($$env:STUDIO_PAYLOAD); try { if ([BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($$stream)).Replace($\'-$\',$\'$\') -ne $\'${HASH}$\') { exit 1 } } finally { $$stream.Dispose() }"'
  Pop $0
  StrCmp $0 0 valid_${CODE}
  !insertmacro SetupFailure ${CODE} "Invalid or incomplete ${NAME}. Use the matching Budget3D Studio 1.0.0 files."
valid_${CODE}:
!macroend

Name "Budget3D Studio"
BrandingText "Budget3D Studio  /  Windows 1.0.0"
VIProductVersion "1.0.0.0"
VIAddVersionKey "ProductName" "Budget3D Studio"
VIAddVersionKey "FileDescription" "Budget3D Studio Setup"
VIAddVersionKey "FileVersion" "1.0.0.0"
VIAddVersionKey "ProductVersion" "1.0.0"
VIAddVersionKey "LegalCopyright" "Budget3D Studio contributors"
!define MUI_UNICON "..\docs\assets\icon.ico"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "..\docs\assets\installerHeader.bmp"
OutFile "${STAGE}\Budget3D Studio Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\Budget3D Studio"
!define MUI_ICON "..\docs\assets\icon.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "..\docs\assets\installerSidebar.bmp"
!define MUI_WELCOMEPAGE_TITLE "Install or repair Budget3D Studio"
!define MUI_WELCOMEPAGE_TEXT "Close Studio before continuing.$\r$\n$\r$\n$PackageText$\r$\n$\r$\nKeep the setup files together. Setup checks each archive before installation and does not download anything."
!ifdef TEST_WIZARD
  !define MUI_PAGE_CUSTOMFUNCTION_SHOW ContinueTest
!endif
!insertmacro MUI_PAGE_WELCOME
!define MUI_PAGE_CUSTOMFUNCTION_PRE ChooseLocation
!define MUI_DIRECTORYPAGE_TEXT_TOP "Choose an empty folder on a drive with enough free space. $PackageText"
!ifdef TEST_WIZARD
  !define MUI_PAGE_CUSTOMFUNCTION_SHOW SelectTestFolder
!endif
!insertmacro MUI_PAGE_DIRECTORY
!define MUI_INSTFILESPAGE_FINISHHEADER_TEXT "Studio setup complete"
!define MUI_INSTFILESPAGE_FINISHHEADER_SUBTEXT "The application and local runtimes are installed."
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "Budget3D Studio is installed"
!define MUI_FINISHPAGE_TEXT "$PackageText$\r$\n$\r$\nOpen Studio to check GPU compatibility. If you have a custom model folder, reset it to Default in Settings to use bundled models."
!define MUI_FINISHPAGE_RUN_TEXT "Open Budget3D Studio"
!define MUI_FINISHPAGE_RUN "$INSTDIR\Budget3D Studio.exe"
!define MUI_FINISHPAGE_RUN_NOTCHECKED
!ifdef TEST_WIZARD
  !define MUI_PAGE_CUSTOMFUNCTION_SHOW ContinueTest
!endif
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
!ifdef TEST_WIZARD
  !ifndef TEST
    !error "Wizard automation requires TEST"
  !endif
  !ifndef TEST_ID
    !error "Wizard automation requires an isolated test registration"
  !endif
  !include "test_wizard.nsh"
!endif

Function .onInit
  IfFileExists "$EXEDIR\studio.bin" studioFound
  !insertmacro SetupFailure 10 "Missing studio.bin. Place it next to Budget3D Studio Setup.exe."
studioFound:
  StrCpy $HasModels 0
  StrCpy $RequiredKB ${PAYLOAD_KB}
  StrCpy $PackageText "App only. Add model.bin next to Setup and restart Setup for a full offline installation."
  IfFileExists "$EXEDIR\model.bin" full appOnly
full:
  StrCpy $HasModels 1
  IntOp $RequiredKB $RequiredKB + ${MODEL_KB}
  StrCpy $PackageText "Full offline installation. Setup found studio.bin and model.bin. Models are stored in the installation folder."
  Goto detect
appOnly:
  MessageBox MB_YESNO|MB_ICONQUESTION "model.bin was not found. Install Studio without the offline models?" /SD IDYES IDYES detect
  SetErrorLevel 25
  Quit
detect:
  SectionSetSize 0 $RequiredKB
  StrCpy $RepairDir ""
  !ifdef KEY
    ReadRegStr $0 HKCU "${KEY}" "InstallLocation"
    StrCmp $0 "" done
    IfFileExists "$0\.budget3d-release" 0 done
    StrCpy $RepairDir $0
    StrCpy $INSTDIR $0
done:
  !endif
FunctionEnd

Function ChooseLocation
  StrCmp $RepairDir "" +2
  Abort
FunctionEnd

Section
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File "/oname=7za.exe" "${ZIP}"
  IfFileExists "$INSTDIR\.budget3d-release" repair
  IfFileExists "$INSTDIR\*.*" 0 checkSpace
  FindFirst $5 $6 "$INSTDIR\*.*"
scan:
  StrCmp $6 "" empty
  StrCmp $6 "." skip
  StrCmp $6 ".." skip
  FindClose $5
  Goto occupied
skip:
  FindNext $5 $6
  Goto scan
empty:
  FindClose $5
checkSpace:
  ; Resolve the nearest existing parent, including mounted volumes.
  StrCpy $1 "$INSTDIR"
parent:
  IfFileExists "$1\*.*" available
  ${GetParent} "$1" $2
  StrCmp $2 "" spaceError
  StrCmp $1 $2 spaceError
  StrCpy $1 $2
  Goto parent
available:
  StrCpy $2 $1 1 -1
  StrCmp $2 "\" +2
  StrCpy $1 "$1\"
  System::Call 'kernel32::GetDiskFreeSpaceExW(w r1, *l .r3, p 0, p 0) i .r4'
  StrCmp $4 0 spaceError
  System::Int64Op $3 / 1024
  Pop $3
  !ifdef TEST
    !ifdef TEST_FREE_KB
      StrCpy $3 ${TEST_FREE_KB}
    !endif
  !endif
  System::Int64Op $3 < $RequiredKB
  Pop $4
  StrCmp $4 0 verify
  IntOp $4 $3 / 1024
  IntOp $5 $RequiredKB + 1023
  IntOp $5 $5 / 1024
  !insertmacro SetupFailure 11 "Not enough space. Allow $5 MiB for Studio. This drive has $4 MiB free. Choose another drive."
spaceError:
  !insertmacro SetupFailure 12 "Unable to check free disk space. Choose another installation folder."
occupied:
  !insertmacro SetupFailure 13 "Destination already exists and is not a managed installation."
repair:
  !insertmacro CheckStudioClosed
  Goto checkSpace
verify:
  !insertmacro VerifyPayload "studio.bin" "${DIGEST}" 16
  StrCmp $HasModels 1 0 extract
  !insertmacro VerifyPayload "model.bin" "${MODEL_DIGEST}" 26
extract:
  ClearErrors
  CreateDirectory "$INSTDIR"
  IfErrors writeError
  FileOpen $1 "$INSTDIR\.budget3d-release" w
  IfErrors writeError
  FileClose $1
  Goto unpack
writeError:
  !insertmacro SetupFailure 15 "Cannot write to the installation folder. Choose a writable location or check permissions."
unpack:
  DetailPrint "Extracting Studio and AI runtimes..."
  nsExec::ExecToLog '"$PLUGINSDIR\7za.exe" x -t7z -bsp1 "$EXEDIR\studio.bin" "-o$INSTDIR" -y'
  Pop $0
  StrCmp $0 0 models
  !insertmacro SetupFailure 17 "Studio extraction failed. Check free space and rerun Setup."
models:
  StrCmp $HasModels 1 0 shortcuts
  DetailPrint "Extracting offline models. This can take several minutes..."
  nsExec::ExecToLog '"$PLUGINSDIR\7za.exe" x -tzip -bsp1 "$EXEDIR\model.bin" "-o$INSTDIR\resources\studio\models" -y'
  Pop $0
  StrCmp $0 0 shortcuts
  !insertmacro SetupFailure 27 "Model extraction failed. Check free space and rerun Setup."
shortcuts:
  SetOutPath "$INSTDIR"
  ClearErrors
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  IfErrors 0 uninstallerReady
  !insertmacro SetupFailure 19 "Unable to write the uninstaller. Check available space and write permissions, then rerun Setup."
uninstallerReady:
  !ifndef TEST
  SetOutPath "$INSTDIR"
  CreateShortcut "$DESKTOP\Budget3D Studio.lnk" "$INSTDIR\Budget3D Studio.exe"
  CreateShortcut "$SMPROGRAMS\Budget3D Studio.lnk" "$INSTDIR\Budget3D Studio.exe"
  !endif
  !ifdef KEY
  ClearErrors
  WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${KEY}" "DisplayName" "Budget3D Studio"
  WriteRegStr HKCU "${KEY}" "DisplayVersion" "1.0.0"
  WriteRegDWORD HKCU "${KEY}" "EstimatedSize" $RequiredKB
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\Budget3D Studio.exe"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${KEY}" "ModifyPath" '"$EXEPATH"'
  IfErrors 0 registered
  !insertmacro SetupFailure 20 "Studio files were installed but registration failed. Rerun Setup to repair."
registered:
  !endif
SectionEnd

Section "Uninstall"
  IfFileExists "$INSTDIR\.budget3d-release" markerFound
  !insertmacro SetupFailure 21 "Missing installation marker. No files were removed."
markerFound:
  !insertmacro CheckStudioClosed
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File "/oname=files.txt" "${STAGE}\files.txt"
  ClearErrors
  FileOpen $1 "$PLUGINSDIR\files.txt" r
  IfErrors manifestError
  StrCpy $7 0
  ; Use extended Windows paths even when the standard NSIS file check fails.
  StrCpy $8 "\\?\$INSTDIR"
  StrCpy $9 $INSTDIR 2
  StrCmp $9 "\\" 0 manifestStart
  StrCpy $9 $INSTDIR "" 2
  StrCpy $8 "\\?\UNC\$9"
manifestStart:
  FileSeek $1 2 SET
next:
  ClearErrors
  FileReadUTF16LE $1 $2
  IfErrors done
  ${TrimNewLines} "$2" $2
  StrCmp $2 "" next
  StrCpy $9 "$8\$2"
  System::Call 'kernel32::DeleteFileW(w r9) i .r3 ?e'
  Pop $4
  StrCmp $3 0 0 next
  ; Missing files and directories are normal when retrying partial removal.
  StrCmp $4 2 next
  StrCmp $4 3 next
  StrCpy $7 1
  Goto next
manifestError:
  !insertmacro SetupFailure 22 "Cannot read the installed file list. Run Setup to repair before uninstalling."
done:
  FileClose $1
  StrCmp $7 0 removed
  !insertmacro SetupFailure 23 "Some files are still in use. Close Studio and run Uninstall again."
removed:
  !ifndef TEST
  Delete "$DESKTOP\Budget3D Studio.lnk"
  Delete "$SMPROGRAMS\Budget3D Studio.lnk"
  !endif
  !ifdef KEY
  ReadRegStr $0 HKCU "${KEY}" "InstallLocation"
  StrCmp $0 "$INSTDIR" 0 +2
  DeleteRegKey HKCU "${KEY}"
  !endif
  Delete "$INSTDIR\Uninstall.exe"
  DetailPrint "User models and outputs have been preserved."
SectionEnd
