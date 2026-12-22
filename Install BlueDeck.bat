@echo off
rem Builds BlueDeck on this PC and adds desktop and Start menu icons. Run it once.
setlocal
title Installing BlueDeck
cd /d "%~dp0"
set "TARGET=%LOCALAPPDATA%\Programs\BlueDeck"
set "VENV=%LOCALAPPDATA%\BlueDeck-build"

echo.
echo  Installing BlueDeck. This takes a few minutes and needs the internet once.
echo.
where py >nul 2>nul || (echo  Python is missing. Get it from https://www.python.org/downloads/ and run this again. & goto failed)
py -3 -c "import sys; sys.exit(sys.version_info < (3, 11) or sys.maxsize < 2**32)" || (echo  BlueDeck needs 64-bit Python 3.11 or newer. & goto failed)

echo  [1/4] Preparing a private build folder...
if exist "%VENV%" rmdir /s /q "%VENV%"
py -3 -m venv "%VENV%" || goto failed
set "PY=%VENV%\Scripts\python.exe"

echo  [2/4] Downloading the parts it needs...
"%PY%" -c "import sys; sys.exit(sys.version_info[:2] != (3, 14))"
if errorlevel 1 (
  "%PY%" -m pip install --quiet --disable-pip-version-check -r requirements.txt "pyinstaller>=6.15,<7" || goto failed
) else (
  "%PY%" -m pip install --quiet --disable-pip-version-check --only-binary=:all: --require-hashes -r packaging\requirements.lock || goto failed
)

echo  [3/4] Building the program...
"%PY%" -m PyInstaller --noconfirm --clean --log-level ERROR --distpath "%VENV%\dist" --workpath "%VENV%\build" packaging\bluedeck.spec || goto failed
if not exist "%VENV%\dist\BlueDeck\BlueDeck.exe" goto failed
start "" /wait "%VENV%\dist\BlueDeck\BlueDeck.exe" --check
if errorlevel 1 (echo  The program was built but a part did not load. See %LOCALAPPDATA%\BlueDeck\log.txt & goto failed)

echo  [4/4] Adding the icons...
taskkill /f /im BlueDeck.exe >nul 2>nul
rem Early test versions were called BlueBuds: keep their settings, remove the old program.
taskkill /f /im BlueBuds.exe >nul 2>nul
if not exist "%LOCALAPPDATA%\BlueDeck\settings.json" for %%F in (settings.json battery.json) do if exist "%LOCALAPPDATA%\BlueBuds\%%F" copy /y "%LOCALAPPDATA%\BlueBuds\%%F" "%LOCALAPPDATA%\BlueDeck\" >nul
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v BlueBuds /f >nul 2>nul
timeout /t 2 /nobreak >nul
robocopy "%VENV%\dist\BlueDeck" "%TARGET%" /mir /njh /njs /ndl /nfl /np >nul
if errorlevel 8 goto failed
powershell -NoProfile -Command "$t = Join-Path $env:TARGET 'BlueDeck.exe'; $s = New-Object -ComObject WScript.Shell; foreach ($d in 'Desktop', 'Programs') { $l = $s.CreateShortcut((Join-Path ([Environment]::GetFolderPath($d)) 'BlueDeck.lnk')); $l.TargetPath = $t; $l.WorkingDirectory = $env:TARGET; $l.Save() }" || goto failed
rmdir /s /q "%VENV%"
if exist "%LOCALAPPDATA%\Programs\BlueBuds\BlueBuds.exe" rmdir /s /q "%LOCALAPPDATA%\Programs\BlueBuds"
powershell -NoProfile -Command "foreach ($d in 'Desktop', 'Programs') { Remove-Item -ErrorAction SilentlyContinue (Join-Path ([Environment]::GetFolderPath($d)) 'BlueBuds.lnk') }"

echo.
echo  Done. Double-click BlueDeck on your desktop from now on.
echo.
start "" "%TARGET%\BlueDeck.exe"
pause
exit /b 0

:failed
echo.
echo  Something went wrong, and nothing was changed on your desktop.
echo  Take a screenshot of this window so it can be fixed.
echo.
pause
exit /b 1
