@echo off
setlocal enableextensions
title HostStick - Stop

rem This file lives in the "Windows" folder; the HostStick folder is one level up.
cd /d "%~dp0.."
set "ROOT=%CD%"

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

echo Stopping HostStick (saving worlds)...
%PY% "%ROOT%\hoststick.py" stop %*
echo.
echo   HostStick stopped.
echo.
pause
exit /b 0

:nopython
echo.
echo   Python 3 was not found on this computer.
echo   HostStick needs Python 3 to run.
echo.
pause
exit /b 1
