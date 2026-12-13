"""Configuration, persistent user profile, and secure API key resolution."""

from __future__ import annotations

import json
import os
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


DEFAULT_MODEL = "google/gemini-3.6-flash-free"
DEFAULT_BASE_URL = "https://api.thesys.dev/v1"
DEFAULT_THEME = "tokyo-night"
DEFAULT_BORDER_STYLE = "rounded"  # rounded | sharp
DEFAULT_TEXT_STYLE = "crisp"      # crisp | compact | airy
CACHE_DIR = Path("/tmp/openui-vi-cache")


def get_config_path() -> Path:
    override = os.environ.get("OPENUI_VI_CONFIG")
    if override and override.strip():
        return Path(override.strip()).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg).expanduser() if xdg and xdg.strip() else Path.home() / ".config"
    return base / "openui-vi" / "config.json"


def load_user_config(path: Path | None = None) -> dict[str, Any]:
    cfg_path = path or get_config_path()
    if not cfg_path.is_file():
        return {}
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8", errors="replace"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_user_config(data: dict[str, Any], path: Path | None = None) -> Path | None:
    cfg_path = path or get_config_path()
    try:
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        existing = load_user_config(cfg_path)
        merged = {**existing, **{k: v for k, v in data.items() if v is not None}}
        cfg_path.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")
        try:
            os.chmod(cfg_path, 0o600)
        except OSError:
            pass
        return cfg_path
    except OSError:
        return None


def _parse_dotenv_for_key(path: Path, target_keys: tuple[str, ...]) -> str | None:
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
        if k.strip() not in target_keys:
            continue
        val = v.strip()
        if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
            val = val[1:-1]
        if val:
            return val
    return None


def _is_openai_base_url(base_url: str | None) -> bool:
    if not base_url:
        return False
    host = urllib.parse.urlparse(base_url).netloc.lower().split(":", 1)[0]
    return host in ("api.openai.com", "openai.azure.com") or host.endswith(".openai.azure.com")


def resolve_api_key_with_source(
    explicit_key: str | None = None,
    base_url: str | None = None,
) -> tuple[str | None, str]:
    """Resolve API key and its source without ever overriding saved setup or leaking OpenAI keys."""
    if explicit_key and explicit_key.strip():
        return explicit_key.strip(), "explicit"

    user_cfg = load_user_config()
    cfg_key = user_cfg.get("api_key")
    if isinstance(cfg_key, str) and cfg_key.strip():
        return cfg_key.strip(), "saved setup"

    eff_url = base_url or str(user_cfg.get("base_url") or DEFAULT_BASE_URL)
    openai_ok = _is_openai_base_url(eff_url)
    blocked_openai = False

    for env_name in ("OPENUI_API_KEY", "THESYS_API_KEY", "OPENAI_API_KEY"):
        env_val = os.environ.get(env_name)
        if env_val and env_val.strip():
            if env_name == "OPENAI_API_KEY" and not openai_ok:
                blocked_openai = True
                continue
            return env_val.strip(), f"env:{env_name}"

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
    key_names = ("OPENUI_API_KEY", "THESYS_API_KEY", "OPENAI_API_KEY") if openai_ok else ("OPENUI_API_KEY", "THESYS_API_KEY")
    for candidate in candidates:
        found = _parse_dotenv_for_key(candidate, key_names)
        if found:
            return found, f"dotenv:{candidate.name}"

    if blocked_openai:
        return None, "blocked:OPENAI_API_KEY->non-openai-url"
    return None, "none"


def resolve_api_key(explicit_key: str | None = None, base_url: str | None = None) -> str | None:
    """Resolve API key from explicit arg, saved setup, env exports, or .env files. Never logs key."""
    key, _ = resolve_api_key_with_source(explicit_key=explicit_key, base_url=base_url)
    return key


def resolve_setting(
    explicit: str | None,
    env_names: tuple[str, ...],
    config_key: str,
    default: str,
) -> str:
    if explicit and explicit.strip():
        return explicit.strip()
    for env_name in env_names:
        val = os.environ.get(env_name)
        if val and val.strip():
            return val.strip()
    user_cfg = load_user_config()
    cfg_val = user_cfg.get(config_key)
    if isinstance(cfg_val, str) and cfg_val.strip():
        return cfg_val.strip()
    return default


@dataclass
class AppConfig:
    profile_name: str = "default"
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    api_key: str | None = None
    theme: str = DEFAULT_THEME
    border_style: str = DEFAULT_BORDER_STYLE
    text_style: str = DEFAULT_TEXT_STYLE
    cache_dir: Path = field(default_factory=lambda: CACHE_DIR)
    max_tool_rounds: int = 5
    image_protocol: str = "auto"  # auto | kitty | sixel | halfblock | none

    @classmethod
    def from_sources(
        cls,
        *,
        profile_name: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        theme: str | None = None,
        border_style: str | None = None,
        text_style: str | None = None,
        image_protocol: str = "auto",
    ) -> "AppConfig":
        resolved_url = resolve_setting(base_url, ("OPENUI_BASE_URL", "OPENAI_BASE_URL"), "base_url", DEFAULT_BASE_URL)
        return cls(
            profile_name=resolve_setting(profile_name, ("OPENUI_PROFILE_NAME",), "profile_name", "default"),
            model=resolve_setting(model, ("OPENUI_MODEL", "OPENAI_MODEL"), "model", DEFAULT_MODEL),
            base_url=resolved_url,
            api_key=resolve_api_key(api_key, base_url=resolved_url),
            theme=resolve_setting(theme, ("OPENUI_THEME",), "theme", DEFAULT_THEME),
            border_style=resolve_setting(border_style, ("OPENUI_BORDER_STYLE",), "border_style", DEFAULT_BORDER_STYLE),
            text_style=resolve_setting(text_style, ("OPENUI_TEXT_STYLE",), "text_style", DEFAULT_TEXT_STYLE),
            image_protocol=image_protocol,
        )

    def get_api_key(self) -> str | None:
        return resolve_api_key(self.api_key, base_url=self.base_url)

    def get_api_key_source(self) -> str:
        _, src = resolve_api_key_with_source(self.api_key, base_url=self.base_url)
        return src
