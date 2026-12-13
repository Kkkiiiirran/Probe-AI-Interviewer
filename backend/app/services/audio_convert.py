from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path


def ensure_wav(path: Path) -> Path:
    """Return a wav path. Converts via ffmpeg when the input is not wav."""
    if path.suffix.lower() == ".wav":
        return path
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        # Try imageio-ffmpeg bundled binary
        try:
            import imageio_ffmpeg

            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception as e:
            raise RuntimeError(
                "ffmpeg not found; install ffmpeg or imageio-ffmpeg to decode browser audio"
            ) from e

    out = path.with_suffix(".wav")
    if out.exists() and out.stat().st_mtime >= path.stat().st_mtime:
        return out

    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(path),
        "-ac",
        "1",
        "-ar",
        "16000",
        str(out),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr[-400:]}")
    return out
