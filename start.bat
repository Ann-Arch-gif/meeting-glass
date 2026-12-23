@echo off
setlocal
cd /d "%~dp0"
set "VENV=venv"
if not exist "venv\Scripts\pythonw.exe" if exist "..\smooth-criminal" set "VENV=..\venv"
if not exist "%VENV%\Scripts\pythonw.exe" (
  echo Please run setup.bat first.
  pause
  exit /b 1
)
start "" "%VENV%\Scripts\pythonw.exe" run.py %*
