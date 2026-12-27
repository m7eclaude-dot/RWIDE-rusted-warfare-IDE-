@echo off
cd /d "%~dp0"
where py >nul 2>nul && (py -m rwide %*) || (python -m rwide %*)
pause
