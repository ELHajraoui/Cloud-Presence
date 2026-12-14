@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Cloud Presence - Windows Installer
set "CPROOT=%~dp0"
set "CPBUILD=%TEMP%\CloudPresenceBuild-%RANDOM%-%RANDOM%"
set "CPINSTALL=%LOCALAPPDATA%\CloudPresence\Application"
set "CPBACKUP=%LOCALAPPDATA%\CloudPresence\Application.previous"
echo Cloud Presence - Original Engine Edition for Windows
echo.
echo This builds the app once on your Windows PC. Internet access is required.
echo Close any running Cloud Presence or original GFN Rich Presence app first.
tasklist /FI "IMAGENAME eq CloudPresence.exe" /NH | find /I "CloudPresence.exe" >nul
if not errorlevel 1 (
  echo Quit Cloud Presence from the system tray, then open this installer again.
  goto fail
)
call :findpython
if not defined PYTHON (
  echo Python 3.12 x64 is required only to build the app.
  where winget.exe >nul 2>&1
  if errorlevel 1 (
    echo Install Python 3.12 x64 from https://www.python.org/downloads/windows/ and run this installer again.
    goto fail
  )
  choice /C YN /M "Install Python 3.12 from the official WinGet package now"
  if errorlevel 2 goto fail
  winget install --id Python.Python.3.12 --exact --scope user --accept-source-agreements
  if errorlevel 1 goto fail
  call :findpython
  if not defined PYTHON (
    echo Python was not detected yet. Close this installer and run it again.
    goto fail
  )
)
echo Using "%PYTHON%"
"%PYTHON%" -c "import sys,platform; assert sys.version_info[:2]==(3,12) and sys.maxsize>2**32 and platform.machine().lower() in ('amd64','x86_64'), 'Python 3.12 x64 required'"
if errorlevel 1 goto fail
mkdir "%CPBUILD%" || goto fail
echo Downloading original GeForce NOW Rich Presence v3.3.5...
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/KarmaDevz/GeForce-NOW-Rich-Presence/archive/refs/tags/v3.3.5.zip' -OutFile (Join-Path $env:CPBUILD 'source.zip'); Expand-Archive -LiteralPath (Join-Path $env:CPBUILD 'source.zip') -DestinationPath (Join-Path $env:CPBUILD 'source')"
if errorlevel 1 goto fail
set "CPSOURCE="
for /d %%D in ("%CPBUILD%\source\*") do set "CPSOURCE=%%~fD"
if not defined CPSOURCE goto fail
if not exist "%CPSOURCE%\src\core\presence_manager.py" goto fail
"%PYTHON%" "%CPROOT%patch_upstream.py" "%CPSOURCE%"
if errorlevel 1 goto fail
copy /Y "%CPROOT%cloud_launcher.py" "%CPSOURCE%\cloud_launcher.py" >nul || goto fail
copy /Y "%CPROOT%game_resolver.py" "%CPSOURCE%\game_resolver.py" >nul || goto fail
copy /Y "%CPROOT%cloud_session.py" "%CPSOURCE%\cloud_session.py" >nul || goto fail
echo Preparing build dependencies...
"%PYTHON%" -m venv "%CPBUILD%\venv"
if errorlevel 1 goto fail
set "VENV_PY=%CPBUILD%\venv\Scripts\python.exe"
"%VENV_PY%" -m pip install --disable-pip-version-check -r "%CPSOURCE%\requirements.txt" "pyinstaller>=6.11,<7"
if errorlevel 1 goto fail
echo Building Cloud Presence.exe - this can take several minutes...
pushd "%CPSOURCE%" || goto fail
"%VENV_PY%" -m PyInstaller --noconfirm --clean --windowed --onedir --name CloudPresence --paths "%CPSOURCE%" --add-data "config;config" --add-data "lang;lang" --add-data "assets;assets" --hidden-import win32com.client --hidden-import win32gui --hidden-import win32process --icon "%CPROOT%cloud_presence.ico" cloud_launcher.py
set "BUILD_RESULT=%ERRORLEVEL%"
popd
if not "%BUILD_RESULT%"=="0" goto fail
if not exist "%CPSOURCE%\dist\CloudPresence\CloudPresence.exe" goto fail
echo Installing to your user account...
if not exist "%LOCALAPPDATA%\CloudPresence" (
  mkdir "%LOCALAPPDATA%\CloudPresence" || goto fail
)
if exist "%CPBACKUP%" (
  echo A previous backup exists. It will be retained in a timestamped folder.
  set "CPARCHIVE=%LOCALAPPDATA%\CloudPresence\Application.previous-%RANDOM%-%RANDOM%"
  call :archivebackup
  if errorlevel 1 goto fail
)
if exist "%CPINSTALL%" (
  move "%CPINSTALL%" "%CPBACKUP%" >nul || goto fail
)
mkdir "%CPINSTALL%" || goto rollback
robocopy "%CPSOURCE%\dist\CloudPresence" "%CPINSTALL%" /E /R:2 /W:1 /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 goto rollback
if not exist "%CPINSTALL%\CloudPresence.exe" goto rollback
copy /Y "%CPROOT%Uninstall.cmd" "%LOCALAPPDATA%\CloudPresence\Uninstall.cmd" >nul || goto rollback
copy /Y "%CPROOT%UPSTREAM-LICENSE.txt" "%CPINSTALL%\UPSTREAM-LICENSE.txt" >nul || goto rollback
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $w=New-Object -ComObject WScript.Shell; $exe=Join-Path $env:CPINSTALL 'CloudPresence.exe'; $menu=Join-Path ([Environment]::GetFolderPath('Programs')) 'Cloud Presence'; New-Item -ItemType Directory -Path $menu -Force | Out-Null; $dirs=@($menu, [Environment]::GetFolderPath('DesktopDirectory')); foreach($d in $dirs){$s=$w.CreateShortcut((Join-Path $d 'Cloud Presence.lnk')); $s.TargetPath=$exe; $s.WorkingDirectory=$env:CPINSTALL; $s.Description='Cloud Presence'; $s.Save()}; $u=$w.CreateShortcut((Join-Path $menu 'Uninstall Cloud Presence.lnk')); $u.TargetPath=Join-Path (Split-Path $env:CPINSTALL -Parent) 'Uninstall.cmd'; $u.WorkingDirectory=Split-Path $env:CPINSTALL -Parent; $u.Save()"
if errorlevel 1 (
  echo The app was installed, but shortcuts could not be created.
  echo You can still open "%CPINSTALL%\CloudPresence.exe".
)
echo.
echo Installed successfully! Open Cloud Presence from the Start Menu or desktop.
echo To start on login, right-click its tray icon and choose Start with Windows.
start "" "%CPINSTALL%\CloudPresence.exe"
rmdir /s /q "%CPBUILD%" >nul 2>&1
pause
exit /b 0

:findpython
set "PYTHON="
for /f "delims=" %%P in ('py -3.12-64 -c "import sys; print(sys.executable)" 2^>nul') do set "PYTHON=%%P"
if defined PYTHON exit /b 0
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PYTHON=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if defined PYTHON exit /b 0
if exist "%ProgramFiles%\Python312\python.exe" set "PYTHON=%ProgramFiles%\Python312\python.exe"
exit /b 0

:archivebackup
move "%CPBACKUP%" "%CPARCHIVE%" >nul
exit /b %ERRORLEVEL%

:rollback
echo Installation copy failed. Restoring the previous version if available.
if exist "%CPINSTALL%" rmdir /s /q "%CPINSTALL%"
if exist "%CPBACKUP%" move "%CPBACKUP%" "%CPINSTALL%" >nul
goto fail

:fail
echo.
echo Installation did not finish. The existing app was not intentionally removed.
echo If there is an error above, send a screenshot of it.
echo Temporary build path: "%CPBUILD%"
pause
exit /b 1
