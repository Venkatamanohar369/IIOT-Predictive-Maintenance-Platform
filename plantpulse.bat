@echo off
setlocal
python -c "import sys" >nul 2>&1
if %errorlevel%==0 (
    python "%~dp0plantpulse.py" %*
    exit /b %errorlevel%
)
py -3 -c "import sys" >nul 2>&1
if %errorlevel%==0 (
    py -3 "%~dp0plantpulse.py" %*
    exit /b %errorlevel%
)
python3 "%~dp0plantpulse.py" %*
exit /b %errorlevel%
