@echo off
rem SteamVR Virtual Cockpit を起動する (リポジトリの直下で。入口は run_vc.py)
cd /d "%~dp0"
set PYTHONDONTWRITEBYTECODE=1
python.exe run_vc.py
if errorlevel 1 pause
