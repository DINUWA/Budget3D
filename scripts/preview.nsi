Unicode true
RequestExecutionLevel user
!include "MUI2.nsh"
!include "TextFunc.nsh"
!include "FileFunc.nsh"
!ifndef PAYLOAD_KB
  !error "Calculate PAYLOAD_KB with payload_size.ps1"
!endif
Var RepairDir
!ifdef TEST
  !ifdef TEST_ID
    !define KEY "Software\Budget3DStudioTests\${TEST_ID}"
  !endif
!else
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Budget3DStudioPreview"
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

Name "Budget3D Studio Preview"
BrandingText "Budget3D Studio  /  Windows Preview"
VIProductVersion "0.1.0.0"
VIAddVersionKey "ProductName" "Budget3D Studio Preview"
VIAddVersionKey "FileDescription" "Budget3D Studio Setup"
VIAddVersionKey "FileVersion" "0.1.0.0"
VIAddVersionKey "ProductVersion" "0.1.0 Preview"
VIAddVersionKey "LegalCopyright" "Budget3D Studio contributors"
!define MUI_UNICON "..\docs\assets\icon.ico"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "..\docs\assets\installerHeader.bmp"
OutFile "${STAGE}\Budget3D-Preview.exe"
InstallDir "$LOCALAPPDATA\Programs\Budget3D Studio Preview"
!define MUI_ICON "..\docs\assets\icon.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "..\docs\assets\installerSidebar.bmp"
!define MUI_WELCOMEPAGE_TITLE "Install or repair Budget3D Studio"
!define MUI_WELCOMEPAGE_TEXT "Close Budget3D Studio before continuing. Keep Studio.7z beside this installer. Setup verifies and installs the application and AI runtimes. Existing model downloads and outputs are preserved.$\r$\n$\r$\nOn first launch, select a language and review GPU support. Download weights only when you choose a model."
!ifdef TEST_WIZARD
  !define MUI_PAGE_CUSTOMFUNCTION_SHOW ContinueTest
!endif
!insertmacro MUI_PAGE_WELCOME
!define MUI_PAGE_CUSTOMFUNCTION_PRE ChooseLocation
!define MUI_DIRECTORYPAGE_TEXT_TOP "Choose an empty folder for Studio and its runtimes. Model downloads need additional space. Choose their folder in Settings after setup."
!ifdef TEST_WIZARD
  !define MUI_PAGE_CUSTOMFUNCTION_SHOW SelectTestFolder
!endif
!insertmacro MUI_PAGE_DIRECTORY
!define MUI_INSTFILESPAGE_FINISHHEADER_TEXT "Studio setup complete"
!define MUI_INSTFILESPAGE_FINISHHEADER_SUBTEXT "The application and local runtimes are installed."
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "Budget3D Studio is installed"
!define MUI_FINISHPAGE_TEXT "Open Studio to check your GPU and choose a workflow.$\r$\n$\r$\nManage optional downloads in Settings > Model Management. You can choose a model folder there before downloading.$\r$\n$\r$\nKeep both setup files together for repairs."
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
  StrCpy $RepairDir ""
  !ifdef KEY
    ReadRegStr $0 HKCU "${KEY}" "InstallLocation"
    StrCmp $0 "" legacy
    IfFileExists "$0\.budget3d-preview" managed legacy
legacy:
    !ifdef TEST
    Goto done
    !else
    StrCpy $0 "$LOCALAPPDATA\Programs\Budget3D Studio Preview"
    IfFileExists "$0\Uninstall.exe" 0 done
    IfFileExists "$0\.budget3d-preview" managed done
    !endif
managed:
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
  !ifdef STUDIO_UPDATE
    !if /FileExists "${STUDIO_UPDATE}\resources\app.asar"
      ${GetParameters} $0
      StrCmp $0 "/S /STUDIOASAR" 0 normalInstall
      IfSilent 0 normalInstall
      IfFileExists "$EXEDIR\desktop.next" patchError
      SetOutPath "$EXEDIR"
      ClearErrors
      File "/oname=desktop.next" "${STUDIO_UPDATE}\resources\app.asar"
      IfErrors patchError
      SetErrorLevel 0
      Quit
patchError:
      SetErrorLevel 24
      Quit
normalInstall:
    !endif
  !endif
  AddSize ${PAYLOAD_KB}
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File "/oname=7za.exe" "${ZIP}"
  IfFileExists "$EXEDIR\Studio.7z" archiveFound
  !insertmacro SetupFailure 10 "Studio.7z is missing. Place it beside Setup and try again."
archiveFound:
  IfFileExists "$INSTDIR\.budget3d-preview" repair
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
  System::Int64Op $3 < ${PAYLOAD_KB}
  Pop $4
  StrCmp $4 0 verify
  IntOp $4 $3 / 1024
  IntOp $5 ${PAYLOAD_KB} + 1023
  IntOp $5 $5 / 1024
  !insertmacro SetupFailure 11 "Not enough space. Allow $5 MiB for Studio. This drive has $4 MiB free. Choose another drive."
spaceError:
  !insertmacro SetupFailure 12 "Unable to check free disk space. Choose another installation folder."
occupied:
  !insertmacro SetupFailure 13 "Destination already exists and is not a managed installation."
repair:
  !insertmacro CheckStudioClosed
verify:
  DetailPrint "1 of 4  /  Verifying Studio.7z before installation..."
  System::Call 'Kernel32::SetEnvironmentVariable(t "STUDIO_PAYLOAD", t "$EXEDIR\Studio.7z")'
  nsExec::ExecToLog '"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "if ([BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([IO.File]::OpenRead($$env:STUDIO_PAYLOAD))).Replace($\'-$\',$\'$\') -ne $\'${DIGEST}$\') { exit 1 }"'
  Pop $0
  StrCmp $0 0 extract
  !insertmacro SetupFailure 16 "Missing or invalid Studio.7z. Place the original archive beside Budget3D-Preview.exe."
extract:
  ClearErrors
  CreateDirectory "$INSTDIR"
  IfErrors writeError
  FileOpen $1 "$INSTDIR\.budget3d-preview" w
  IfErrors writeError
  FileClose $1
  Goto unpack
writeError:
  !insertmacro SetupFailure 15 "Cannot write to the installation folder. Choose a writable location or check permissions."
unpack:
  DetailPrint "2 of 4  /  Extracting Studio, Python and AI runtimes. This may take several minutes."
  SetDetailsPrint listonly
  nsExec::ExecToLog '"$PLUGINSDIR\7za.exe" x "$EXEDIR\Studio.7z" "-o$INSTDIR" -y'
  Pop $0
  SetDetailsPrint both
  StrCmp $0 0 shortcuts
  !insertmacro SetupFailure 17 "Extraction failed. Close the app, check free space and rerun setup to repair."
shortcuts:
  DetailPrint "3 of 4  /  Installing the desktop application and uninstaller..."
  !ifdef STUDIO_UPDATE
  SetOutPath "$INSTDIR"
  ClearErrors
  File /r "${STUDIO_UPDATE}\*"
  IfErrors 0 overlayReady
  !insertmacro SetupFailure 18 "Unable to update Studio. Close the app and retry."
overlayReady:
  !endif
  ClearErrors
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  IfErrors 0 uninstallerReady
  !insertmacro SetupFailure 19 "Unable to write the uninstaller. Check available space and write permissions, then rerun Setup."
uninstallerReady:
  DetailPrint "4 of 4  /  Checking hardware and registering Studio..."
  !ifdef STUDIO_UPDATE
  SetOutPath "$INSTDIR\resources\studio"
  DetailPrint "Checking Radeon compatibility..."
  nsExec::ExecToLog '"$OUTDIR\python\python.exe" -E -s -B "backend\amd_setup.py" --detect'
  Pop $0
  StrCmp $0 0 0 amd_end
  MessageBox MB_YESNO|MB_DEFBUTTON2 "Install the experimental AMD ROCm 7.2.1 runtime for Idol and Turbo? This downloads several GB. Requires Windows 11 and AMD driver 26.2.2. Close Studio before continuing. Choose No to skip." /SD IDNO IDYES amd_install IDNO amd_end
amd_install:
  DetailPrint "Downloading and verifying the Radeon runtime..."
  nsExec::ExecToLog '"$OUTDIR\python\python.exe" -E -s -B -u "backend\amd_setup.py"'
  Pop $0
  StrCmp $0 0 amd_end
  MessageBox MB_OK|MB_ICONEXCLAMATION "Radeon setup failed. See the installation details. Studio was installed. Check your driver and network, then rerun Setup." /SD IDOK
amd_end:
  !endif
  !ifndef TEST
  SetOutPath "$INSTDIR"
  CreateShortcut "$DESKTOP\Budget3D Studio Preview.lnk" "$INSTDIR\Budget3D Studio.exe"
  CreateShortcut "$SMPROGRAMS\Budget3D Studio Preview.lnk" "$INSTDIR\Budget3D Studio.exe"
  !endif
  !ifdef KEY
  ClearErrors
  WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${KEY}" "DisplayName" "Budget3D Studio Preview"
  WriteRegStr HKCU "${KEY}" "DisplayVersion" "0.1.0 Preview"
  WriteRegDWORD HKCU "${KEY}" "EstimatedSize" ${PAYLOAD_KB}
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\Budget3D Studio.exe"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${KEY}" "ModifyPath" '"$EXEPATH"'
  IfErrors 0 registered
  !insertmacro SetupFailure 20 "Studio files were installed but registration failed. Rerun Setup to repair."
registered:
  !endif
SectionEnd

Section "Uninstall"
  IfFileExists "$INSTDIR\.budget3d-preview" markerFound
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
  Delete "$DESKTOP\Budget3D Studio Preview.lnk"
  Delete "$SMPROGRAMS\Budget3D Studio Preview.lnk"
  !endif
  !ifdef KEY
  ReadRegStr $0 HKCU "${KEY}" "InstallLocation"
  StrCmp $0 "$INSTDIR" 0 +2
  DeleteRegKey HKCU "${KEY}"
  !endif
  Delete "$INSTDIR\Uninstall.exe"
  DetailPrint "User models and outputs have been preserved."
SectionEnd
