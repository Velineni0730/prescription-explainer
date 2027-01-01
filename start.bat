@echo off
cd /d "%~dp0backend"
where py >nul 2>nul && (py app.py) || (python app.py)
pause
