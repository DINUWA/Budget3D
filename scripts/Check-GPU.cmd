@echo off
setlocal
set "STUDIO=%LOCALAPPDATA%\Programs\Budget3D Studio Preview\resources\studio"
for /f "tokens=2,*" %%A in ('reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\Budget3DStudioPreview" /v InstallLocation 2^>nul') do if "%%A"=="REG_SZ" set "STUDIO=%%B\resources\studio"
if not exist "%STUDIO%\python\python.exe" (
  echo Studio was not found at its registered or default location. See PHASE7.md for custom installations.
  pause
  exit /b 2
)
set "REPORT=%~dp0GPU-%RANDOM%-%RANDOM%"
"%STUDIO%\python\python.exe" -I -B "%~dp0gpu_trial.py" --studio "%STUDIO%" --target auto --output "%REPORT%"
set "RESULT=%ERRORLEVEL%"
if exist "%REPORT%\gpu.json" echo GPU probe report saved in "%REPORT%"
echo This check does not run generation.
pause
exit /b %RESULT%
