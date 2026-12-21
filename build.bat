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
.venv\Scripts\python.exe make_icon.py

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
    app.py
