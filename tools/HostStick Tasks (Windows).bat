@echo off
setlocal enableextensions
title HostStick - Tasks

rem Advanced HostStick commands (status, custom port, server list, ...).
cd /d "%~dp0.."
set "ROOT=%CD%"

set "PY="
if exist "%ROOT%\runtime\python\windows-x64\python\python.exe" set PY="%ROOT%\runtime\python\windows-x64\python\python.exe"
if not defined PY (
  where py >nul 2>nul
  if not errorlevel 1 set "PY=py -3"
)
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  where python3 >nul 2>nul
  if not errorlevel 1 set "PY=python3"
)
if not defined PY goto nopython

%PY% "%ROOT%\hoststick.py" --help
echo.
echo   ------------------------------------------------------------
echo    Type a HostStick command and press Enter. Examples:
echo      status
echo      start --port 64002
echo      list
echo      stop
echo    Leave it blank and press Enter to close.
echo   ------------------------------------------------------------
echo.
set "CMD="
set /p "CMD=HostStick> "
if not defined CMD exit /b 0
echo.
%PY% "%ROOT%\hoststick.py" %CMD%
echo.
pause
exit /b 0

:nopython
echo.
echo   HostStick needs Python 3, which this computer does not have.
echo   Run "Setup Python (Windows).bat" once, then try again.
echo.
pause
exit /b 1
