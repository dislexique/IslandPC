@echo off
cd /d "%~dp0"
python -m pip install -r requirements.txt pyinstaller || goto :error
python -m PyInstaller --noconfirm --clean --noconsole --name IslandPC --collect-all winrt dynamic_island.py || goto :error

set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 7\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe"
if not exist "%ISCC%" (
    echo Inno Setup introuvable. Lance : winget install JRSoftware.InnoSetup
    goto :error
)
"%ISCC%" installer.iss || goto :error
echo.
echo Termine : Output\IslandPC-Setup.exe
pause
exit /b 0

:error
echo.
echo La compilation a echoue, lis le message au-dessus.
pause
exit /b 1
