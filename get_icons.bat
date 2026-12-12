@echo off
rem Double-click once: installs the icons inside TaskMaster, so they show even when the icon CDN is blocked.
cd /d "%~dp0"
venv\Scripts\python.exe manage.py install_icons
echo.
pause
