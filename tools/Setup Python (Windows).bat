@echo off
setlocal enableextensions
title HostStick - Setup Python

rem Downloads a self-contained Python into runtime\python\windows-x64 so
rem HostStick runs on a computer with no Python installed. Needs internet once.
cd /d "%~dp0.."
set "ROOT=%CD%"

echo Downloading a private Python for HostStick (about 20 MB, once)...
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\tools\fetch-python.ps1"
if errorlevel 1 (
  echo.
  echo   Download failed. Check your internet connection and try again.
  echo.
  pause
  exit /b 1
)
echo.
echo   Done. Now use "Start HostStick (Windows).bat" in the Launchers folder.
echo.
pause
exit /b 0
