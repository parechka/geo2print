@echo off
rem geo2print: start the local server and open http://127.0.0.1:8765 in the browser
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo geo2print is not installed yet. Run install_windows.bat first.
    pause
    exit /b 1
)
echo Close this window or press Ctrl+C to stop geo2print.
".venv\Scripts\python.exe" server.py --open
pause
