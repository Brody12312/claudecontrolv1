@echo off
REM Builds ClaudePilot.exe (run this on Windows, with Python 3.10+ installed)
python -m pip install -r requirements.txt
python -m PyInstaller --onefile --console --name ClaudePilot pilot.py
echo.
echo Done! Your executable is in the "dist" folder: dist\ClaudePilot.exe
pause
