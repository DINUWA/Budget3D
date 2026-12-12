@echo off
rem Budget3D Studio backend (dev)
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo [!] backend\.venv not found. Run scripts\setup.ps1 first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" app.py
