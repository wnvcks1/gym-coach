@echo off
chcp 65001 >nul
cd /d "%~dp0python"
set PYTHONDONTWRITEBYTECODE=1
set PYTHONIOENCODING=utf-8
python -B test_app.py
pause
