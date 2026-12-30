@echo off
cd /d "%~dp0"
echo Starting Model Mod Builder from source...
py -3 app.py
if errorlevel 1 (
    echo.
    echo Could not start. Make sure Python 3 is installed.
    pause
)