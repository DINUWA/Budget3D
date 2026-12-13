Unicode true
RequestExecutionLevel user
!include "MUI2.nsh"
!include "TextFunc.nsh"
!ifndef PAYLOAD_KB
  !error "Calculate PAYLOAD_KB with payload_size.ps1"
!endif
Var RepairDir
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Budget3DStudioPreview"
Name "Budget3D Studio Preview"
OutFile "${STAGE}\Budget3D-Preview.exe"
InstallDir "$LOCALAPPDATA\Programs\Budget3D Studio Preview"
!define MUI_ICON "..\docs\assets\icon.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "..\docs\assets\installerSidebar.bmp"
!define MUI_WELCOMEPAGE_TITLE "Install or repair Budget3D Studio"
!define MUI_WELCOMEPAGE_TEXT "Close Budget3D Studio before continuing. Keep Studio.7z beside this installer. Setup verifies and installs the application and AI runtimes. Existing model downloads and outputs are preserved.$\r$\n$\r$\nAfter installation, choose models in Settings > Model Management."
!insertmacro MUI_PAGE_WELCOME
!define MUI_PAGE_CUSTOMFUNCTION_PRE ChooseLocation
!define MUI_DIRECTORYPAGE_TEXT_TOP "Choose an empty folder for Studio and its runtimes. Model downloads need additional space. Choose their folder in Settings after setup."
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\Budget3D Studio.exe"
!define MUI_FINISHPAGE_RUN_NOTCHECKED
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
Function .onInit
  StrCpy $RepairDir ""
  !ifndef TEST
    ReadRegStr $0 HKCU "${KEY}" "InstallLocation"
    StrCmp $0 "" legacy
    IfFileExists "$0\.budget3d-preview" managed legacy
legacy:
    StrCpy $0 "$LOCALAPPDATA\Programs\Budget3D Studio Preview"
    IfFileExists "$0\Uninstall.exe" 0 done
    IfFileExists "$0\.budget3d-preview" managed done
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
  AddSize ${PAYLOAD_KB}
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File "/oname=7za.exe" "${ZIP}"
  IfFileExists "$INSTDIR\.budget3d-preview" verify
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
  GetFullPathName $2 "$1\.."
  StrCmp $2 "" spaceError
  StrCmp $1 $2 spaceError
  StrCpy $1 $2
  Goto parent
available:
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
  Abort "Insufficient disk space. Choose a drive with more free space."
spaceError:
  Abort "Unable to check free disk space. Choose another installation folder."
occupied:
  Abort "Destination already exists and is not a managed installation."
verify:
  DetailPrint "Checking Studio.7z..."
  System::Call 'Kernel32::SetEnvironmentVariable(t "STUDIO_PAYLOAD", t "$EXEDIR\Studio.7z")'
  nsExec::ExecToLog '"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "if ([BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([IO.File]::OpenRead($$env:STUDIO_PAYLOAD))).Replace($\'-$\',$\'$\') -ne $\'${DIGEST}$\') { exit 1 }"'
  Pop $0
  StrCmp $0 0 extract
  Abort "Missing or invalid Studio.7z. Place the original archive beside Budget3D-Preview.exe."
extract:
  CreateDirectory "$INSTDIR"
  FileOpen $1 "$INSTDIR\.budget3d-preview" w
  FileClose $1
  DetailPrint "Installing Budget3D Studio, Python and AI runtimes..."
  nsExec::ExecToLog '"$PLUGINSDIR\7za.exe" x "$EXEDIR\Studio.7z" "-o$INSTDIR" -y'
  Pop $0
  StrCmp $0 0 shortcuts
  Abort "Extraction failed. Close the app, check free space and rerun setup to repair."
shortcuts:
  !ifdef STUDIO_UPDATE
  SetOutPath "$INSTDIR"
  ClearErrors
  File /r "${STUDIO_UPDATE}\*"
  IfErrors 0 +2
  Abort "Unable to update Studio. Close the app and retry."
  !endif
  WriteUninstaller "$INSTDIR\Uninstall.exe"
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
  WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${KEY}" "DisplayName" "Budget3D Studio Preview"
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\Budget3D Studio.exe"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${KEY}" "ModifyPath" '"$EXEPATH"'
  !endif
SectionEnd

Section "Uninstall"
  IfFileExists "$INSTDIR\.budget3d-preview" +2
  Abort "Missing installation marker."
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File "/oname=files.txt" "${STAGE}\files.txt"
  FileOpen $1 "$PLUGINSDIR\files.txt" r
  FileSeek $1 2 SET
next:
  ClearErrors
  FileReadUTF16LE $1 $2
  IfErrors done
  ${TrimNewLines} "$2" $2
  StrCmp $2 "" next
  Delete "$INSTDIR\$2"
  Goto next
done:
  FileClose $1
  !ifndef TEST
  Delete "$DESKTOP\Budget3D Studio Preview.lnk"
  Delete "$SMPROGRAMS\Budget3D Studio Preview.lnk"
  DeleteRegKey HKCU "${KEY}"
  !endif
  Delete "$INSTDIR\Uninstall.exe"
  DetailPrint "User models and outputs have been preserved."
SectionEnd
