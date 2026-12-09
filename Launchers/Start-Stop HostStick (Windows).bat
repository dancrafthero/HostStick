@echo off
setlocal enableextensions
title HostStick

rem Starts HostStick if it is stopped, or stops it if it is running.
rem The HostStick folder is one level up from "Launchers".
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

%PY% "%ROOT%\hoststick.py" toggle %*
echo.
pause
exit /b 0

:nopython
echo.
echo   HostStick needs Python 3, which this computer does not have.
echo   Run "Setup Python (Windows).bat" in the tools folder once (it downloads
echo   a private copy into the drive - needs internet), then run this again.
echo.
pause
exit /b 1
