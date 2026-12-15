"""Rebuild timeline edits from the unchanged stereo masters."""
from pathlib import Path
from typing import Literal

import numpy as np
import soundfile as sf
from pydantic import BaseModel, Field


class Cut(BaseModel):
    # Fractions of the timeline at this step, independent of playback speed.
    start: float = Field(ge=0, lt=1)
    end: float = Field(gt=0, le=1)
    scope: str
    action: Literal["delete", "keep"]


def render_cuts(source: Path, destination: Path, name: str, cuts: list[Cut], frames: int):
    samples, rate = sf.read(source, dtype="float32", frames=frames, always_2d=True)
    if len(samples) < frames:
        samples = np.pad(samples, ((0, frames - len(samples)), (0, 0)))
    for cut in cuts:
        if cut.scope not in ("all", name):
            continue
        start, end = round(cut.start * len(samples)), round(cut.end * len(samples))
        if end <= start:
            raise ValueError("Empty selection")
        if cut.scope == "all":
            if cut.action == "keep":
                samples = samples[start:end]
            else:
                samples = np.concatenate((samples[:start], samples[end:]))
            if len(samples) < rate // 20:
                raise ValueError("Keep at least 0.05 seconds of audio.")
        elif cut.action == "delete":
            samples[start:end] = 0
        else:
            samples[:start] = 0
            samples[end:] = 0
    sf.write(destination, samples, rate, subtype="FLOAT")
