@echo off
cd /d "%~dp0"
py -3.12 -c "import tkinter" >nul 2>&1
if errorlevel 1 (
    python -X utf8 tools\desktop.py
    if errorlevel 1 pause
) else (
    start "" pyw -3.12 -X utf8 tools\desktop.py
)
