@echo off
rem Backend (with the SDK) and frontend tests. Run setupdev.bat first.
setlocal
cd /d "%~dp0" || exit /b 1
"env\Scripts\python.exe" -m pip install -r requirements-dev.txt || exit /b 1
"env\Scripts\python.exe" -m pytest || exit /b 1
cd frontend || exit /b 1
call npm test
exit /b %errorlevel%
