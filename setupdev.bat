@echo off
rem FinTrack setup for Windows. Safe to run again. No administrator rights needed.
setlocal
cd /d "%~dp0" || exit /b 1

if exist "env\Scripts\python.exe" goto install
if exist "env" goto foreign_env

set "PY=py -3.12"
%PY% -c "import sys" >nul 2>&1 && goto create
set "PY=py -3.11"
%PY% -c "import sys" >nul 2>&1 && goto create
set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info[:2] not in [(3, 11), (3, 12)])" >nul 2>&1 && goto create
echo ERROR: Python 3.11 or 3.12 is required. Install it from https://www.python.org/downloads/
exit /b 1

:create
echo Creating the Python environment in env\ ...
%PY% -m venv env
if errorlevel 1 goto venv_failed

:install
"env\Scripts\python.exe" -u "scripts\setup_app.py"
exit /b %errorlevel%

:foreign_env
echo ERROR: env\ exists but has no env\Scripts\python.exe. Rename or delete it, then run setup again.
exit /b 1

:venv_failed
echo ERROR: could not create the Python environment.
exit /b 1
