#!/usr/bin/env python3
"""
Audio Processor launcher (standard library only).

- First run: creates ./venv and installs requirements.txt (takes a few minutes).
- Every run: reinstalls dependencies only if requirements.txt changed.
- Starts app.py and restarts it automatically after an in-app update.
"""
import hashlib
import os
import subprocess
import sys
import venv
from pathlib import Path

BASE = Path(__file__).resolve().parent
VENV = BASE / "venv"
REQ = BASE / "requirements.txt"
REQ_STAMP = VENV / ".requirements.sha256"
UPDATE_EXIT_CODE = 42


def venv_python():
    return VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def requirements_hash():
    return hashlib.sha256(REQ.read_bytes()).hexdigest()


def ensure_environment():
    if not venv_python().exists():
        print("First-time setup: creating Python environment...")
        venv.create(VENV, with_pip=True)
    if not REQ_STAMP.exists() or REQ_STAMP.read_text() != requirements_hash():
        print("Installing/updating dependencies (this can take several minutes)...")
        py = str(venv_python())
        subprocess.check_call([py, "-m", "pip", "install", "--upgrade", "pip"])
        subprocess.check_call([py, "-m", "pip", "install", "-r", str(REQ)])
        REQ_STAMP.write_text(requirements_hash())


def main():
    if sys.version_info < (3, 9):
        sys.exit("Python 3.9 or newer is required.")
    os.chdir(BASE)
    ensure_environment()

    env = os.environ.copy()
    first_start = True
    while True:
        if not first_start:
            env["AP_NO_BROWSER"] = "1"  # the open page reloads itself after an update
        first_start = False
        code = subprocess.call([str(venv_python()), "app.py"], env=env)
        if code == UPDATE_EXIT_CODE:
            print("Update installed. Restarting...")
            ensure_environment()  # picks up any new dependencies
            continue
        sys.exit(code)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except subprocess.CalledProcessError as e:
        print(f"\nSetup failed: {e}")
        input("Press Enter to close...")
        sys.exit(1)
