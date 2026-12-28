@echo off
chcp 65001 >nul
cd /d "%~dp0python"
set PYTHONDONTWRITEBYTECODE=1
set PYTHONIOENCODING=utf-8
set /p CODE=폰 화면에 뜬 번호 6자리: 
python -B backup.py --pair "%CODE%"
pause
