Unicode true
RequestExecutionLevel user
Name "Budget3D Studio Preview"
OutFile "${STAGE}\Budget3D-Preview.exe"
InstallDir "$LOCALAPPDATA\Programs\Budget3D Studio Preview"
ShowInstDetails show
Page instfiles
Section
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File "/oname=7za.exe" "${ZIP}"
  IfFileExists "$INSTDIR\*.*" occupied
  DetailPrint "Checking Studio.7z..."
  System::Call 'Kernel32::SetEnvironmentVariable(t "STUDIO_PAYLOAD", t "$EXEDIR\Studio.7z")'
  nsExec::ExecToLog '"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "if ((Get-FileHash -LiteralPath $$env:STUDIO_PAYLOAD -Algorithm SHA256).Hash -ne $\'${DIGEST}$\') { exit 1 }"'
  Pop $0
  StrCmp $0 0 extract
  Abort "Missing or invalid Studio.7z. Place the original archive beside Budget3D-Preview.exe."
occupied:
  Abort "Preview folder already exists. Move it before installing to protect existing models and outputs."
extract:
  DetailPrint "Installing Budget3D Studio and Python..."
  nsExec::ExecToLog '"$PLUGINSDIR\7za.exe" x "$EXEDIR\Studio.7z" "-o$INSTDIR" -y'
  Pop $0
  StrCmp $0 0 shortcuts
  Abort "Extraction failed. Check free disk space."
shortcuts:
  CreateShortcut "$DESKTOP\Budget3D Studio Preview.lnk" "$INSTDIR\Budget3D Studio.exe"
  CreateShortcut "$SMPROGRAMS\Budget3D Studio Preview.lnk" "$INSTDIR\Budget3D Studio.exe"
SectionEnd
