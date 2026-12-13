from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from typing import Any

from app.config import settings


def chat_completion(
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.0,
    max_tokens: int = 256,
) -> dict[str, Any]:
    """Call Groq chat completions. Returns content plus usage token counts."""
    api_key = settings.groq_api_key
    if not api_key:
        raise ValueError("GROQ_API_KEY is not set")

    body = {
        "model": settings.groq_model,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "messages": messages,
    }
    data = json.dumps(body).encode("utf-8")

    last_err: Exception | None = None
    for attempt in range(8):
        req = urllib.request.Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=data,
            method="POST",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "Probe/0.1",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            content = payload["choices"][0]["message"]["content"]
            usage = payload.get("usage") or {}
            return {
                "content": content,
                "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                "completion_tokens": int(usage.get("completion_tokens") or 0),
                "total_tokens": int(usage.get("total_tokens") or 0),
            }
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")[:400]
            last_err = ValueError(f"Groq HTTP {e.code}: {err_body}")
            if e.code != 429:
                raise last_err from e
            wait = 1.5 * (attempt + 1)
            m = re.search(r"try again in ([0-9.]+)(ms|s)", err_body, re.I)
            if m:
                wait = float(m.group(1))
                if m.group(2).lower() == "ms":
                    wait = wait / 1000.0
                wait = max(wait, 0.5) + 0.25
            time.sleep(wait)

    assert last_err is not None
    raise last_err
