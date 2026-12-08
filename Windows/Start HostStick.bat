@echo off
setlocal enableextensions
title HostStick - Start

rem This file lives in the "Windows" folder; the HostStick folder is one level up.
cd /d "%~dp0.."
set "ROOT=%CD%"

rem Prefer the Python bundled on the drive (runtime\python); otherwise a system
rem one ("py -3" from the Python Launcher is preferred).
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
echo   HostStick needs Python 3, which this computer does not have.
echo   Double-click "Setup Python.bat" once to download a private copy into
echo   the drive (no install - needs internet), then run this again.
echo.
pause
exit /b 1
