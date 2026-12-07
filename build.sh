#!/bin/sh
# Builds ./dist/ClaudePilot on macOS/Linux
python3 -m pip install -r requirements.txt
python3 -m PyInstaller --onefile --console --name ClaudePilot pilot.py
echo "Done: dist/ClaudePilot"
