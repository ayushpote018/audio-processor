"""Sur practice studio: local-only server (127.0.0.1) plus the in-app updater."""
import logging
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal, Union
from uuid import UUID, uuid4

BASE_DIR = Path(__file__).resolve().parent
PORT = int(os.environ.get("AP_PORT", "5555"))
GITHUB_REPO = "ayushpote018/audio-processor"
GITHUB_BRANCH = "main"
UPDATE_EXIT_CODE = 42  # launcher.py restarts the app when it sees this code


def ensure_ffmpeg():
    """Make sure an `ffmpeg` executable is on PATH (uses the pip-bundled one if none is installed)."""
    if shutil.which("ffmpeg"):
        return
    try:
        import imageio_ffmpeg
        bundled = Path(imageio_ffmpeg.get_ffmpeg_exe())
    except Exception:
        return  # no ffmpeg available; ffmpeg calls will fail with a clear error
    bin_dir = BASE_DIR / "bin"
    bin_dir.mkdir(exist_ok=True)
    target = bin_dir / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if not target.exists():
        shutil.copy2(str(bundled), str(target))
        target.chmod(0o755)
    os.environ["PATH"] = f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"


ensure_ffmpeg()
try:  # lets the Demucs model download verify HTTPS on python.org builds
    import certifi
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
except ImportError:
    pass

import soundfile as sf
from cuts import Cut, render_cuts
from starlette.background import BackgroundTask
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
storage = tempfile.TemporaryDirectory(prefix="sur-")
root = Path(storage.name)
pool = ThreadPoolExecutor(max_workers=1)
slots = threading.BoundedSemaphore(3)
jobs = {}
MAX_MINUTES = 10
modes = {
    1: [],
    2: ["vocals", "instrumental"],
    4: ["vocals", "drums", "bass", "other"],
    6: ["vocals", "drums", "bass", "guitar", "piano", "other"],
}


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", *args],
                   check=True, timeout=180)


def process(folder, mode, state):
    try:
        state["stage"] = "Preparing audio"
        original = folder / "original.wav"
        ffmpeg("-i", folder / "input", "-map", "0:a:0", "-t", str(MAX_MINUTES * 60 + 1), "-ar", "44100",
               "-ac", "2", "-c:a", "pcm_f32le", original)
        if not 0 < sf.info(original).duration <= MAX_MINUTES * 60:
            state["stage"] = f"Use a song up to {MAX_MINUTES} minutes long."
            return
        if mode != 1:
            state["stage"] = "Separating stems"
            model = "htdemucs_6s" if mode == 6 else "htdemucs"
            options = ["--two-stems", "vocals"] if mode == 2 else []
            subprocess.run([sys.executable, "-m", "demucs", "-n", model, "--float32",
                            "-o", folder, *options, original], check=True, timeout=1800)
            for name in modes[mode]:
                source = "no_vocals" if name == "instrumental" else name
                (folder / model / "original" / f"{source}.wav").rename(folder / f"{name}.wav")
        state.update(stage="Ready", tracks=["original", *modes[mode]])
    except (OSError, subprocess.SubprocessError, RuntimeError):
        logging.exception("Processing failed")
        state["stage"] = "Could not process this song. Try another audio file or check the server log."
    finally:
        (folder / "input").unlink(missing_ok=True)
        if "tracks" not in state:
            shutil.rmtree(folder, ignore_errors=True)
            state["failed"] = True
        slots.release()


@app.post("/api/songs/{mode}", status_code=202)
async def upload(mode: int, request: Request):
    if mode not in modes or request.headers.get("x-studio") != "sur":
        raise HTTPException(400, "Invalid upload.")
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "Queue full. Try again shortly.")
    key = uuid4()
    folder = root / str(key)
    try:
        for old, state in list(jobs.items()):
            if ("tracks" in state or state.get("failed")) and time.time() - state["created"] > 86400:
                jobs.pop(old)
                shutil.rmtree(root / str(old), ignore_errors=True)
        folder.mkdir()
        with (folder / "input").open("wb") as output:
            async for chunk in request.stream():
                if output.tell() + len(chunk) > 100 * 1024**2:
                    raise HTTPException(413, "Choose a file under 100 MB.")
                output.write(chunk)
        jobs[key] = dict(stage="Queued", created=time.time())
        pool.submit(process, folder, mode, jobs[key])
    except BaseException:
        slots.release()
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return {"id": key}


@app.get("/api/songs/{key}/status")
def status(key: UUID):
    if key not in jobs:
        raise HTTPException(404, "Session expired. Upload again.")
    return jobs[key]


class Edit(BaseModel):
    cuts: list[Cut] = Field(default_factory=list, max_length=100)
    pitch: int = Field(0, ge=-23, le=23)
    speed: float = Field(1, ge=0.5, le=2)


def ready(key):
    tracks = status(key).get("tracks")
    if not tracks:
        raise HTTPException(409, "Song is still processing.")
    return root / str(key), tracks


@app.post("/api/songs/{key}/edit")
def edit(key: UUID, settings: Edit):
    folder, tracks = ready(key)
    if any(c.scope not in ["all", *tracks[1:]] or c.start >= c.end for c in settings.cuts):
        raise HTTPException(422, "Invalid cut range or track.")
    unchanged = settings.pitch == 0 and settings.speed == 1
    if unchanged and not settings.cuts:
        return {"version": "base"}
    version = str(uuid4())
    target = folder / version
    target.mkdir()
    rate = round(44100 * 2 ** (settings.pitch / 12))
    # Keep each tempo stage between 0.5 and 2 even at the outer octave limits.
    ratio = settings.speed * 44100 / rate
    stages = 2 if 0.25 <= ratio <= 4 else 3
    tempo = ratio ** (1 / stages)
    filters = f"asetrate={rate},aresample=44100" + f",atempo={tempo}" * stages
    try:
        frames = sf.info(folder / "original.wav").frames
        for name in tracks:
            source = folder / f"{name}.wav"
            output = target / f"{name}.wav"
            if settings.cuts:
                intermediate = output if unchanged else target / "trim.wav"
                render_cuts(source, intermediate, name, settings.cuts, frames)
                source = intermediate
            if not unchanged:
                ffmpeg("-i", source, "-af", filters, "-c:a", "pcm_f32le", output)
        (target / "trim.wav").unlink(missing_ok=True)
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError):
        shutil.rmtree(target, ignore_errors=True)
        raise HTTPException(422, "Could not render edits. Keep at least 0.05 seconds.")
    return {"version": version}


def files(key, version):
    folder, tracks = ready(key)
    if version != "base":
        folder /= str(version)
    if not (folder / "original.wav").exists():
        raise HTTPException(404, "Edit unavailable.")
    return folder, tracks


@app.get("/api/songs/{key}/{version}/{track}")
def audio(key: UUID, version: Union[Literal["base"], UUID], track: str):
    folder, tracks = files(key, version)
    if track not in tracks:
        raise HTTPException(404)
    return FileResponse(folder / f"{track}.wav", media_type="audio/wav", filename=f"{track}.wav")


class Mix(BaseModel):
    gains: list[float] = Field(max_length=7)
    format: Literal["wav", "mp3"]


@app.post("/api/songs/{key}/{version}/export")
def export(key: UUID, version: Union[Literal["base"], UUID], mix: Mix):
    folder, tracks = files(key, version)
    if len(mix.gains) != len(tracks) or not all(0 <= g <= 1 for g in mix.gains):
        raise HTTPException(400, "Invalid mix.")
    path = folder / f"{uuid4()}.{mix.format}"
    inputs = [arg for name in tracks for arg in ("-i", folder / f"{name}.wav")]
    weights = " ".join(map(str, mix.gains))
    filters = f"amix=inputs={len(tracks)}:weights='{weights}':normalize=0,alimiter=limit=0.98:level=false:latency=true"
    codec = ["-c:a", "pcm_s24le"] if mix.format == "wav" else ["-b:a", "320k"]
    ffmpeg(*inputs, "-filter_complex", filters, *codec, path)
    return FileResponse(path, filename=f"mix.{mix.format}", background=BackgroundTask(path.unlink))


# ---------------------------------------------------------------------------
# Updates: pull the latest code from GitHub, then exit so launcher.py restarts us
# ---------------------------------------------------------------------------
UPDATE_SKIP = {"uploads", "processed", "venv", "bin", ".git", "__pycache__", ".DS_Store"}


def read_version():
    try:
        return (BASE_DIR / "VERSION").read_text().strip()
    except OSError:
        return "0.0.0"


def _http_get(url, timeout=20):
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        ctx = ssl.create_default_context()
    req = urllib.request.Request(url, headers={"User-Agent": "audio-processor-updater"})
    return urllib.request.urlopen(req, timeout=timeout, context=ctx)


def _version_tuple(v):
    return tuple(int(p) if p.isdigit() else 0 for p in re.split(r"[.\-]", v.strip()))


def fetch_latest_version():
    with _http_get(f"https://raw.githubusercontent.com/{GITHUB_REPO}/{GITHUB_BRANCH}/VERSION") as resp:
        return resp.read().decode().strip()


@app.get("/api/version")
def api_version():
    return {"version": read_version()}


@app.get("/api/update/check")
def api_update_check():
    current = read_version()
    try:
        latest = fetch_latest_version()
    except Exception as e:
        return {"current": current, "update_available": False, "error": str(e)}
    return {"current": current, "latest": latest,
            "update_available": _version_tuple(latest) > _version_tuple(current)}


@app.post("/api/update/apply")
def api_update_apply():
    if (BASE_DIR / ".git").exists():
        raise HTTPException(400, "This is a development checkout (.git present). Update it with git pull.")
    try:
        zip_url = f"https://github.com/{GITHUB_REPO}/archive/refs/heads/{GITHUB_BRANCH}.zip"
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = Path(tmp) / "update.zip"
            with _http_get(zip_url, timeout=120) as resp, open(zip_path, "wb") as f:
                shutil.copyfileobj(resp, f)
            with zipfile.ZipFile(zip_path) as z:
                z.extractall(tmp)
            roots = [p for p in Path(tmp).iterdir() if p.is_dir()]
            if not roots:
                raise HTTPException(500, "Downloaded update was empty")
            for src in roots[0].iterdir():
                if src.name in UPDATE_SKIP:
                    continue
                dst = BASE_DIR / src.name
                if src.is_dir():
                    if dst.exists():
                        shutil.rmtree(dst)
                    shutil.copytree(src, dst)
                else:
                    shutil.copy2(src, dst)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"Update failed: {e}")
    # Exit after the response is sent; launcher.py sees this code and restarts the app.
    threading.Timer(1.0, lambda: os._exit(UPDATE_EXIT_CODE)).start()
    return {"success": True}


# Must be last: it catches every path not matched above.
app.mount("/", StaticFiles(directory=BASE_DIR / "dist-studio", html=True))


def _port_in_use():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", PORT)) == 0


def _exit_when_parent_dies():
    """Safety net: if the launcher disappears (terminal closed), don't linger as an orphan."""
    parent = os.getppid()

    def watch():
        while True:
            time.sleep(2)
            if os.getppid() != parent:
                os._exit(0)

    threading.Thread(target=watch, daemon=True).start()


if __name__ == "__main__":
    import uvicorn
    if _port_in_use():
        print(f"Audio Processor is already running on port {PORT}. Opening it in your browser.")
        webbrowser.open(f"http://localhost:{PORT}")
        sys.exit(0)
    if os.name != "nt" and os.environ.get("AP_LAUNCHER"):
        _exit_when_parent_dies()
    if not os.environ.get("AP_NO_BROWSER"):
        threading.Timer(1.5, lambda: webbrowser.open(f"http://localhost:{PORT}")).start()
    # 127.0.0.1: only this computer can reach the app
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
