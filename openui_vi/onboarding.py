"""Interactive first-run onboarding & configuration wizard for openui-vi / viframe."""

from __future__ import annotations

import getpass
import sys
from typing import Callable

from .config import (
    DEFAULT_BASE_URL,
    DEFAULT_BORDER_STYLE,
    DEFAULT_MODEL,
    DEFAULT_TEXT_STYLE,
    DEFAULT_THEME,
    AppConfig,
    get_config_path,
    load_user_config,
    save_user_config,
)

_C_RESET = "\x1b[0m"
_C_BOLD = "\x1b[1m"
_C_BLUE = "\x1b[38;2;122;162;247m"
_C_PURPLE = "\x1b[38;2;187;154;247m"
_C_GREEN = "\x1b[38;2;158;206;106m"
_C_MUTED = "\x1b[38;2;122;132;158m"
_C_TEXT = "\x1b[38;2;192;202;245m"


def should_run_onboarding(force: bool = False) -> bool:
    if force:
        return True
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return False
    cfg_path = get_config_path()
    if cfg_path.is_file():
        return False
    return True


def run_onboarding(
    config: AppConfig | None = None,
    *,
    input_fn: Callable[[str], str] = input,
    secret_fn: Callable[[str], str] = getpass.getpass,
    output_fn: Callable[[str], None] = print,
) -> AppConfig:
    """Prompt for Profile Name, API Key, Base URL, Model, and Theme/Appearance."""
    existing = load_user_config()
    cur_name = existing.get("profile_name") or (config.profile_name if config else "default")
    cur_url = existing.get("base_url") or (config.base_url if config else DEFAULT_BASE_URL)
    cur_model = existing.get("model") or (config.model if config else DEFAULT_MODEL)
    cur_theme = existing.get("theme") or (config.theme if config else DEFAULT_THEME)
    cur_border = existing.get("border_style") or (config.border_style if config else DEFAULT_BORDER_STYLE)
    cur_text = existing.get("text_style") or (config.text_style if config else DEFAULT_TEXT_STYLE)
    cur_key = existing.get("api_key") or (config.get_api_key() if config else None)

    output_fn("")
    output_fn(f"{_C_BLUE}╭──────────────────────────────────────────────────────────────╮{_C_RESET}")
    output_fn(f"{_C_BLUE}│{_C_RESET} {_C_BOLD}{_C_TEXT}viframe / openui-vi v2 Setup{_C_RESET}                                {_C_BLUE}│{_C_RESET}")
    output_fn(f"{_C_BLUE}│{_C_RESET} {_C_MUTED}Press Enter to keep defaults. Env exports always override.{_C_RESET}   {_C_BLUE}│{_C_RESET}")
    output_fn(f"{_C_BLUE}╰──────────────────────────────────────────────────────────────╯{_C_RESET}")

    name_in = input_fn(f"{_C_PURPLE}1. Profile Name{_C_RESET} [{cur_name}]: ").strip()
    profile_name = name_in or str(cur_name)

    key_hint = "configured (Enter to keep)" if cur_key else "optional — Enter for local skills/demo"
    key_in = secret_fn(f"{_C_PURPLE}2. API Key{_C_RESET} [{key_hint}]: ").strip()
    api_key = key_in or cur_key

    url_in = input_fn(f"{_C_PURPLE}3. Base URL{_C_RESET} [{cur_url}]: ").strip()
    base_url = url_in or str(cur_url)

    model_in = input_fn(f"{_C_PURPLE}4. Model{_C_RESET} [{cur_model}]: ").strip()
    model = model_in or str(cur_model)

    theme_in = input_fn(
        f"{_C_PURPLE}5. Theme{_C_RESET} (tokyo-night/midnight/catppuccin/gruvbox/nord) [{cur_theme}]: "
    ).strip().lower()
    theme = theme_in if theme_in in ("tokyo-night", "midnight", "catppuccin", "gruvbox", "nord") else str(cur_theme)

    border_in = input_fn(
        f"{_C_PURPLE}6. Border Style{_C_RESET} (rounded/sharp) [{cur_border}]: "
    ).strip().lower()
    border_style = border_in if border_in in ("rounded", "sharp") else str(cur_border)

    saved_path = save_user_config(
        {
            "profile_name": profile_name,
            "api_key": api_key,
            "base_url": base_url,
            "model": model,
            "theme": theme,
            "border_style": border_style,
            "text_style": cur_text,
        }
    )

    output_fn(f"{_C_GREEN}✓ Saved profile '{profile_name}' to {saved_path}{_C_RESET}")
    output_fn(
        f"{_C_MUTED}Tip: You can also export OPENUI_API_KEY / THESYS_API_KEY, OPENUI_BASE_URL, OPENUI_MODEL anytime.{_C_RESET}\n"
    )

    return AppConfig.from_sources(
        profile_name=profile_name,
        api_key=api_key,
        base_url=base_url,
        model=model,
        theme=theme,
        border_style=border_style,
        text_style=cur_text,
        image_protocol=config.image_protocol if config else "auto",
    )
