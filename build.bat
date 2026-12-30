@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Create the virtual environment and install requirements first.
    pause
    exit /b 1
)
if not exist "icon.png" (
    echo Put icon.png next to app.py before building.
    pause
    exit /b 1
)
rem Remove old output, so a failed build can never look like a new one.
if exist "icon.ico" del /f /q "icon.ico"
if exist "dist\ImageDownloader.exe" del /f /q "dist\ImageDownloader.exe"
if exist "dist\ImageDownloader.exe" (
    echo Close ImageDownloader, then run the build again.
    pause
    exit /b 1
)
.venv\Scripts\python.exe make_icon.py
if errorlevel 1 (
    echo Could not create the icon. Check that icon.png is a valid image.
    pause
    exit /b 1
)

.venv\Scripts\python.exe -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --windowed ^
    --noupx ^
    --name ImageDownloader ^
    --icon icon.ico ^
    --add-data "icon.png;." ^
    --add-data "icon.ico;." ^
    --collect-data customtkinter ^
    --collect-all curl_cffi ^
    --collect-all resvg_py ^
    app.py
if errorlevel 1 (
    echo BUILD FAILED. See the messages above.
    pause
    exit /b 1
)
echo Build finished: dist\ImageDownloader.exe
