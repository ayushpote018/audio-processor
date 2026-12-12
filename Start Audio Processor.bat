@echo off
cd /d "%~dp0"

rem Audio Processor needs Python 3.9-3.13 (3.12 recommended). Newer versions (3.14) are not supported yet.
set PY=
for %%V in (3.12 3.11 3.13 3.10 3.9) do (
    if not defined PY (
        py -%%V -c "import sys" >nul 2>nul && set PY=py -%%V
    )
)
if not defined PY (
    where python >nul 2>nul && (
        python -c "import sys;sys.exit(0 if (3,9)<=sys.version_info[:2]<=(3,13) else 1)" >nul 2>nul && set PY=python
    )
)
if not defined PY (
    echo.
    echo No supported Python found. Audio Processor needs Python 3.12 ^(3.9 to 3.13 work^).
    echo Install Python 3.12 from https://www.python.org/downloads/windows/
    echo ^(you can keep your newer Python installed^) and tick "Add python.exe to PATH".
    echo.
    pause
    exit /b 1
)

echo Audio Processor is running. Close this window to quit.
%PY% launcher.py
pause
