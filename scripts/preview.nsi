Unicode true
RequestExecutionLevel user
!include "MUI2.nsh"
!include "TextFunc.nsh"
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Budget3DStudioPreview"
Name "Budget3D Studio Preview"
OutFile "${STAGE}\Budget3D-Preview.exe"
InstallDir "$LOCALAPPDATA\Programs\Budget3D Studio Preview"
!define MUI_ICON "..\docs\assets\icon.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "..\docs\assets\installerSidebar.bmp"
!define MUI_WELCOMEPAGE_TITLE "Install or repair Budget3D Studio"
!define MUI_WELCOMEPAGE_TEXT "Close Budget3D Studio before continuing. Keep Studio.7z beside this installer. Setup verifies and installs the application and AI runtimes. Existing model downloads and outputs are preserved.$\r$\n$\r$\nAfter installation, choose models in Settings > Model Management."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\Budget3D Studio.exe"
!define MUI_FINISHPAGE_RUN_NOTCHECKED
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
Section
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File "/oname=7za.exe" "${ZIP}"
  IfFileExists "$INSTDIR\.budget3d-preview" verify
  IfFileExists "$INSTDIR\*.*" occupied verify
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
  !ifndef TEST
  SetOutPath "$INSTDIR"
  CreateShortcut "$DESKTOP\Budget3D Studio Preview.lnk" "$INSTDIR\Budget3D Studio.exe"
  CreateShortcut "$SMPROGRAMS\Budget3D Studio Preview.lnk" "$INSTDIR\Budget3D Studio.exe"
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
  DetailPrint "User models and outputs retained in $INSTDIR"
SectionEnd
