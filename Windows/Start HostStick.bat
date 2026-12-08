@echo off
setlocal enableextensions
title HostStick - Start

rem This file lives in the "Windows" folder; the HostStick folder is one level up.
cd /d "%~dp0.."
set "ROOT=%CD%"

rem Find a Python 3 interpreter. "py -3" (the Python Launcher) is preferred;
rem plain "python"/"python3" are the fallbacks.
set "PY="
where py >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  where python3 >nul 2>nul
  if not errorlevel 1 set "PY=python3"
)
if not defined PY goto nopython

echo Starting HostStick...
%PY% "%ROOT%\hoststick.py" start %*
echo.
echo   HostStick panel:  http://127.0.0.1:64001
echo   On your network:  http://YOUR-COMPUTER-IP:64001
echo.
echo   To stop it later, double-click "Stop HostStick.bat".
echo.
pause
exit /b 0

:nopython
echo.
echo   Python 3 was not found on this computer.
echo   HostStick needs Python 3 to run.
echo   Opening the Python download page...
echo.
start "" "https://www.python.org/downloads/windows/"
pause
exit /b 1
