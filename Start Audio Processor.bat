@echo off
cd /d "%~dp0"

set PY=
where py >nul 2>nul && set PY=py -3
if "%PY%"=="" (
    where python >nul 2>nul && set PY=python
)
if "%PY%"=="" (
    echo Python 3 is not installed. Install it from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^) and try again.
    pause
    exit /b 1
)

echo Audio Processor is running. Close this window to quit.
%PY% launcher.py
pause
