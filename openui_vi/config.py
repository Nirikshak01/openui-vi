"""Configuration and secure THESYS_API_KEY resolution."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


DEFAULT_MODEL = "google/gemini-3.6-flash-free"
DEFAULT_BASE_URL = "https://api.thesys.dev/v1"
CACHE_DIR = Path("/tmp/openui-vi-cache")


def _parse_dotenv_for_key(path: Path, target_key: str) -> str | None:
    if not path.is_file():
        return None
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() != target_key:
            continue
        val = v.strip()
        if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
            val = val[1:-1]
        if val:
            return val
    return None


def resolve_api_key(explicit_key: str | None = None) -> str | None:
    """Resolve THESYS_API_KEY from explicit arg, env, or .env files. Never logs key."""
    if explicit_key and explicit_key.strip():
        return explicit_key.strip()
    env_val = os.environ.get("THESYS_API_KEY")
    if env_val and env_val.strip():
        return env_val.strip()

    cwd = Path.cwd()
    repo_root = Path(__file__).resolve().parent.parent
    candidates = [
        cwd / ".env.local",
        cwd / ".env",
        repo_root / ".env.local",
        repo_root / ".env",
        repo_root.parent / "openui.nvim" / ".env",
        Path.home() / ".env",
    ]
    for candidate in candidates:
        found = _parse_dotenv_for_key(candidate, "THESYS_API_KEY")
        if found:
            return found
    return None


@dataclass
class AppConfig:
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    api_key: str | None = None
    cache_dir: Path = field(default_factory=lambda: CACHE_DIR)
    max_tool_rounds: int = 5
    image_protocol: str = "auto"  # auto | kitty | sixel | halfblock | none

    def get_api_key(self) -> str | None:
        return resolve_api_key(self.api_key)
