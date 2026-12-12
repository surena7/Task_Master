@echo off
rem Double-click to put TaskMaster online from this PC and get a link to share.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0go_live.ps1"
if errorlevel 1 pause
