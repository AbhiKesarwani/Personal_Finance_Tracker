@echo off
rem Starts the FinTrack backend and frontend together. Ctrl+C stops both.
rem Options: --backend-port N  --frontend-port N  --check
setlocal
cd /d "%~dp0" || exit /b 1
if not exist "env\Scripts\python.exe" goto not_set_up
"env\Scripts\python.exe" -u "scripts\launch.py" %*
exit /b %errorlevel%

:not_set_up
echo ERROR: the application is not set up. Run setupdev.bat first.
exit /b 1
