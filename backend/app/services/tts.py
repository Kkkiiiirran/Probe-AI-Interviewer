from __future__ import annotations

import asyncio
import concurrent.futures
import uuid
from pathlib import Path

import edge_tts

from app.config import settings

VOICE = "en-US-JennyNeural"


async def synthesize(text: str, out_path: Path | None = None) -> Path:
    out = out_path or (settings.storage_dir / f"tts_{uuid.uuid4().hex}.mp3")
    out.parent.mkdir(parents=True, exist_ok=True)
    communicate = edge_tts.Communicate(text, VOICE)
    await communicate.save(str(out))
    return out


def synthesize_sync(text: str, out_path: Path | None = None) -> Path:
    """Safe from both sync routes and async FastAPI handlers."""

    def _run() -> Path:
        return asyncio.run(synthesize(text, out_path))

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return _run()

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(_run).result()
