@echo off
rem Not yet run on native Windows.
cd /d "%~dp0"
"env\Scripts\python.exe" scripts\generate_sdk.py %*
exit /b %errorlevel%
