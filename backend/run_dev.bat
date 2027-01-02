@echo off
rem Budget3D Studio backend (dev)
cd /d "%~dp0"
if exist ".venv-shared\Scripts\python.exe" (
  ".venv-shared\Scripts\python.exe" app.py
  exit /b %errorlevel%
)
if not exist ".venv\Scripts\python.exe" (
  echo [!] backend\.venv-shared not found. Run scripts\setup.ps1 first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" app.py
