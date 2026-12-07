@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Uninstall Cloud Presence
echo Quit Cloud Presence from the system tray before uninstalling.
tasklist /FI "IMAGENAME eq CloudPresence.exe" /NH | find /I "CloudPresence.exe" >nul
if not errorlevel 1 (
  echo Cloud Presence is still running. Quit it and try again.
  pause
  exit /b 1
)
choice /C YN /M "Remove the installed Cloud Presence application and its shortcuts (keep game cache and logs)"
if errorlevel 2 exit /b 0
set "CPINSTALL=%LOCALAPPDATA%\CloudPresence\Application"
cd /d "%TEMP%"
if exist "%CPINSTALL%" rmdir /s /q "%CPINSTALL%"
if exist "%CPINSTALL%" (
  echo Could not fully remove the app. Make sure it is not running.
  pause
  exit /b 1
)
powershell.exe -NoProfile -Command "$w=@((Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'Cloud Presence.lnk'),(Join-Path ([Environment]::GetFolderPath('Startup')) 'Cloud Presence.lnk'),(Join-Path ([Environment]::GetFolderPath('Programs')) 'Cloud Presence\Cloud Presence.lnk'),(Join-Path ([Environment]::GetFolderPath('Programs')) 'Cloud Presence\Uninstall Cloud Presence.lnk')); foreach($p in $w){Remove-Item -LiteralPath $p -Force -ErrorAction SilentlyContinue}"
echo Cloud Presence has been removed. Your cache, logs and previous backups are retained.
pause
exit /b 0
