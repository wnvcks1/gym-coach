@echo off
chcp 65001 >nul
cd /d "%~dp0python"
set PYTHONDONTWRITEBYTECODE=1
set PYTHONIOENCODING=utf-8
if "%1"=="auto" (echo %date% %time%& python -B backup.py) >> backup\auto.log 2>&1 & exit /b
python -B backup.py
pause
