#!/usr/bin/env python3
"""
Audio Processor launcher (standard library only).

- First run: creates ./venv and installs requirements.txt (takes a few minutes).
- Every run: reinstalls dependencies only if requirements.txt changed.
- Starts app.py and restarts it automatically after an in-app update.
"""
import hashlib
import os
import shutil
import signal
import subprocess
import sys
import venv
from pathlib import Path

BASE = Path(__file__).resolve().parent
VENV = BASE / "venv"
REQ = BASE / "requirements.txt"
REQ_STAMP = VENV / ".requirements.sha256"
UPDATE_EXIT_CODE = 42
MIN_PY, MAX_PY = (3, 9), (3, 13)  # torch<2.9 (needed by demucs 4.0.1) has no 3.14 build


def venv_python():
    return VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def requirements_hash():
    return hashlib.sha256(REQ.read_bytes()).hexdigest()


def py_supported(v):
    return MIN_PY <= tuple(v[:2]) <= MAX_PY


def venv_version():
    try:
        out = subprocess.check_output(
            [str(venv_python()), "-c", "import sys;print(sys.version_info[0],sys.version_info[1])"],
            text=True)
        return tuple(int(x) for x in out.split())
    except Exception:
        return None


def ensure_environment():
    # A venv built with an unsupported/broken Python (e.g. 3.14) must be rebuilt
    if venv_python().exists():
        v = venv_version()
        if v is None or not py_supported(v):
            print("Existing environment was built with an unsupported Python. Rebuilding...")
            shutil.rmtree(VENV, ignore_errors=True)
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
    if not py_supported(sys.version_info):
        sys.exit(
            f"Python {sys.version_info[0]}.{sys.version_info[1]} is not supported.\n"
            "Please install Python 3.12 from https://www.python.org/downloads/ "
            "(you can keep your other Python installed) and run this again.")
    os.chdir(BASE)
    ensure_environment()

    env = os.environ.copy()
    env["AP_LAUNCHER"] = "1"
    first_start = True
    child = None

    def stop_child(*_):
        if child is not None and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()

    def on_signal(signum, _frame):
        stop_child()
        sys.exit(0)

    # Window closed (SIGHUP) or killed (SIGTERM): shut the app down too
    for name in ("SIGHUP", "SIGTERM"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), on_signal)

    try:
        while True:
            if not first_start:
                env["AP_NO_BROWSER"] = "1"  # the open page reloads itself after an update
            first_start = False
            child = subprocess.Popen([str(venv_python()), "app.py"], env=env)
            code = child.wait()
            if code == UPDATE_EXIT_CODE:
                print("Update installed. Restarting...")
                ensure_environment()  # picks up any new dependencies
                continue
            sys.exit(code)
    finally:
        stop_child()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except subprocess.CalledProcessError as e:
        print(f"\nSetup failed: {e}")
        input("Press Enter to close...")
        sys.exit(1)
