@echo off
setlocal
cd /d "%~dp0"
rem If the smooth-criminal app is next to this folder, share its venv.
set "VENV=venv"
if not exist "venv\Scripts\python.exe" if exist "..\smooth-criminal" set "VENV=..\venv"
if not exist "%VENV%\Scripts\python.exe" set "VENV=venv"
if not exist "%VENV%\Scripts\python.exe" (
  echo Creating a Python environment...
  py -m venv venv || python -m venv venv || goto fail
)
echo Installing packages...
"%VENV%\Scripts\python.exe" -m pip install -r requirements.txt || goto fail
echo.
echo Connecting to Claude Desktop...
if not exist "context.md" copy "context.example.md" "context.md" >nul
"%VENV%\Scripts\python.exe" connect_claude.py
echo.
echo Done. Double-click start.bat to open Meeting Glass.
pause
exit /b 0
:fail
echo.
echo Setup stopped because of the error above.
pause
exit /b 1
