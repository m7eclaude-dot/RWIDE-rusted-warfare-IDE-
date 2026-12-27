@echo off
cd /d "%~dp0"
where py >nul 2>nul && (py setup\setup_app.py) || (python setup\setup_app.py)
pause
