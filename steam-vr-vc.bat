@echo off
rem SteamVR Virtual Cockpit を起動する (リポジトリの直下で。入口は OVR_VC.py)
cd /d "%~dp0"
set PYTHONDONTWRITEBYTECODE=1
python.exe OVR_VC.py
if errorlevel 1 pause
