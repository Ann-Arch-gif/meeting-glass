@echo off
setlocal
set "DIR=%LOCALAPPDATA%\Microsoft\WindowsApps"
if not exist "%DIR%" mkdir "%DIR%"
> "%DIR%\glass.cmd" echo @call "%~dp0start.bat" %%*
if errorlevel 1 goto fail
echo Done. Press Windows + R and type one of these:
echo.
echo   glass open    open the app, or show the window again
echo   glass close   hide the window, but keep listening
echo   glass quit    stop and close the app
echo.
pause
exit /b 0
:fail
echo Could not add the command.
pause
exit /b 1
