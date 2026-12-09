"""In-memory TTL cache and async curl HTTP helper with retries & timeouts."""

from __future__ import annotations

import asyncio
import json
import time
import urllib.parse
from typing import Any


class TTLCache:
    """Thread/async-safe in-memory TTL cache for API & scraping results."""

    def __init__(self, default_ttl: float = 120.0) -> None:
        self.default_ttl = default_ttl
        self._store: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Any | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, val = entry
        if time.monotonic() > expires_at:
            self._store.pop(key, None)
            return None
        return val

    def set(self, key: str, value: Any, ttl: float | None = None) -> None:
        dur = self.default_ttl if ttl is None else ttl
        self._store[key] = (time.monotonic() + dur, value)

    def clear(self) -> None:
        self._store.clear()


GLOBAL_CACHE = TTLCache(default_ttl=120.0)


async def http_get_text(
    url: str,
    headers: dict[str, str] | None = None,
    timeout: float = 10.0,
    retries: int = 1,
) -> str:
    """Async HTTP GET using curl with timeout and retry."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme}")
    cmd = [
        "curl",
        "-fsSL",
        "--proto",
        "=http,https",
        "--proto-redir",
        "=http,https",
        "--max-redirs",
        "5",
        "--max-filesize",
        "2097152",
        "--connect-timeout",
        str(max(2, int(timeout // 2))),
        "-m",
        str(max(3, int(timeout))),
        "-A",
        "viframe/0.1 (OpenUI Lang Terminal OS)",
    ]
    for k, v in (headers or {}).items():
        cmd.extend(["-H", f"{k}: {v}"])
    cmd.append(url)

    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            out, err = await proc.communicate()
            if proc.returncode == 0:
                return out.decode("utf-8", errors="replace")
            last_err = RuntimeError(err.decode("utf-8", errors="replace").strip() or f"curl exited {proc.returncode}")
        except Exception as exc:
            last_err = exc
        if attempt < retries:
            await asyncio.sleep(0.35 * (attempt + 1))
    raise RuntimeError(str(last_err or "HTTP GET failed"))


async def http_get_json(
    url: str,
    headers: dict[str, str] | None = None,
    timeout: float = 10.0,
    retries: int = 1,
) -> Any:
    raw = await http_get_text(url, headers=headers, timeout=timeout, retries=retries)
    return json.loads(raw)
