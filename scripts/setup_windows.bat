@echo off
setlocal
cd /d "%~dp0\.."
set "PYTHON_CMD="
py -3.12 -c "import sys" >nul 2>nul && set "PYTHON_CMD=py -3.12"
if defined PYTHON_CMD goto :found
py -3.11 -c "import sys" >nul 2>nul && set "PYTHON_CMD=py -3.11"
if defined PYTHON_CMD goto :found
py -3.13 -c "import sys" >nul 2>nul && set "PYTHON_CMD=py -3.13"
if defined PYTHON_CMD goto :found
py -3.10 -c "import sys" >nul 2>nul && set "PYTHON_CMD=py -3.10"
if defined PYTHON_CMD goto :found
python -c "import sys; raise SystemExit(sys.version_info[:2] not in [(3,10),(3,11),(3,12),(3,13)])" >nul 2>nul && set "PYTHON_CMD=python"
if not defined PYTHON_CMD goto :error
:found
echo Using:
%PYTHON_CMD% --version
%PYTHON_CMD% -m venv .venv
if errorlevel 1 goto :error
.venv\Scripts\python.exe -m pip install --upgrade pip
if errorlevel 1 goto :error
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto :error
echo.
echo Environment setup completed.
pause
exit /b 0
:error
echo.
echo Setup failed. Please install Python 3.10-3.13 and try again.
pause
exit /b 1
