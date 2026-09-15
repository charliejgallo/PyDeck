@echo off
REM Builds PyDeck for Windows into dist\PyDeck\ and a zip of it to share.
REM Usage: double-click it, or run `build_app.bat` from a console.
setlocal
cd /d "%~dp0"

REM --- Find Python 3.10 or newer --------------------------------------------
set "PYLAUNCH="
where py >nul 2>&1 && set "PYLAUNCH=py -3"
if not defined PYLAUNCH (
    where python >nul 2>&1 && set "PYLAUNCH=python"
)
if not defined PYLAUNCH (
    echo.
    echo [X] Python was not found. Install it from https://www.python.org/downloads/
    echo     and tick "Add python.exe to PATH" in the installer.
    pause
    exit /b 1
)

REM --- Virtual environment with the dependencies ---------------------------
if not exist ".venv\Scripts\python.exe" (
    echo == Creating the virtual environment...
    %PYLAUNCH% -m venv .venv || goto :error
    .venv\Scripts\python.exe -m pip install --quiet --upgrade pip || goto :error
    .venv\Scripts\python.exe -m pip install --quiet -r requirements.txt pyinstaller || goto :error
)

echo == Drawing the icons...
.venv\Scripts\python.exe make_icon.py || goto :error

echo == Packaging with PyInstaller...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
.venv\Scripts\pyinstaller.exe PyDeck.spec --noconfirm --log-level WARN || goto :error

echo == Zipping it to share...
powershell -NoProfile -Command "Compress-Archive -Path 'dist\PyDeck\*' -DestinationPath 'dist\PyDeck-windows.zip'" || goto :error

echo.
echo [OK] Done:
echo      dist\PyDeck\PyDeck.exe     (to use on this machine)
echo      dist\PyDeck-windows.zip    (to send to someone)
echo.
pause
exit /b 0

:error
echo.
echo [X] The build failed. See the error above.
pause
exit /b 1
