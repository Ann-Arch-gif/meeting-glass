@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "VENV=venv"
if not exist "venv\Scripts\python.exe" if exist "..\smooth-criminal" set "VENV=..\venv"
"%VENV%\Scripts\python.exe" -m pip install -q pyaudiowpatch
"%VENV%\Scripts\python.exe" check_sound.py
echo.
pause
