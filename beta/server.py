"""Local-only beta. No desktop routes, updater or shared user media."""
import logging
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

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
storage = tempfile.TemporaryDirectory(prefix="practice-beta-")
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


@app.get("/")
@app.get("/beta")
def home():
    return RedirectResponse("/beta/")


@app.post("/beta/api/songs/{mode}", status_code=202)
async def upload(mode: int, request: Request):
    if mode not in modes or request.headers.get("x-studio") != "beta":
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


@app.get("/beta/api/songs/{key}/status")
def status(key: UUID):
    if key not in jobs:
        raise HTTPException(404, "Session expired. Upload again.")
    return jobs[key]


class Edit(BaseModel):
    cuts: list[Cut] = Field(default_factory=list, max_length=100)
    pitch: int = Field(0, ge=-12, le=12)
    speed: float = Field(1, ge=0.5, le=2)


def ready(key):
    tracks = status(key).get("tracks")
    if not tracks:
        raise HTTPException(409, "Song is still processing.")
    return root / str(key), tracks


@app.post("/beta/api/songs/{key}/edit")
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
    tempo = (settings.speed * 44100 / rate) ** 0.5
    filters = f"asetrate={rate},aresample=44100,atempo={tempo},atempo={tempo}"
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


@app.get("/beta/api/songs/{key}/{version}/{track}")
def audio(key: UUID, version: Literal["base"] | UUID, track: str):
    folder, tracks = files(key, version)
    if track not in tracks:
        raise HTTPException(404)
    return FileResponse(folder / f"{track}.wav", media_type="audio/wav", filename=f"{track}.wav")


class Mix(BaseModel):
    gains: list[float] = Field(max_length=7)
    format: Literal["wav", "mp3"]


@app.post("/beta/api/songs/{key}/{version}/export")
def export(key: UUID, version: Literal["base"] | UUID, mix: Mix):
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


app.mount("/beta", StaticFiles(directory=Path(__file__).parent / "dist-studio", html=True))
