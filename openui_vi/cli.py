"""CLI entry point for `openui-vi` / `viframe`."""

from __future__ import annotations

import argparse
import asyncio
import sys

from . import __version__
from .config import DEFAULT_BASE_URL, DEFAULT_MODEL, AppConfig
from .nvim_bridge import run_json_lines
from .onboarding import run_onboarding, should_run_onboarding
from .tui.app import OpenUIViApp
from .tui.themes import BORDER_STYLE_NAMES, TEXT_STYLE_NAMES, THEME_NAMES


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="viframe",
        description="Zero-browser, Vim-native terminal OS for OpenUI Lang 1.0",
    )
    p.add_argument(
        "prompt",
        nargs="*",
        help='Natural language prompt (e.g. "show live system metrics and service health")',
    )
    p.add_argument(
        "--demo",
        nargs="?",
        const="ops",
        choices=["ops", "anime", "math"],
        default=None,
        help="Run offline streaming demo without an API key (default: ops)",
    )
    p.add_argument("--setup", action="store_true", help="Run interactive Name/Key/BaseURL/Model setup wizard")
    p.add_argument("--name", dest="profile_name", default=None, help="Profile name override")
    p.add_argument("--model", default=None, help=f"Gateway model (default: {DEFAULT_MODEL})")
    p.add_argument("--base-url", default=None, help=f"OpenAI-compatible Base URL (default: {DEFAULT_BASE_URL})")
    p.add_argument(
        "--theme",
        choices=list(THEME_NAMES),
        default=None,
        help="Color theme preset",
    )
    p.add_argument(
        "--border",
        choices=list(BORDER_STYLE_NAMES),
        default=None,
        help="Box border style (rounded or sharp)",
    )
    p.add_argument(
        "--text-style",
        choices=list(TEXT_STYLE_NAMES),
        default=None,
        help="Text color & typography style",
    )
    p.add_argument(
        "--image-protocol",
        choices=["auto", "kitty", "sixel", "halfblock", "none"],
        default="auto",
        help="Terminal image protocol override (default: auto)",
    )
    p.add_argument(
        "--json-lines",
        action="store_true",
        help="Experimental JSON-lines stdio mode for viframe.nvim",
    )
    p.add_argument("--version", action="version", version=f"openui-vi {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    prompt_text = " ".join(args.prompt).strip()

    if args.json_lines:
        return asyncio.run(run_json_lines())

    cfg = AppConfig.from_sources(
        profile_name=args.profile_name,
        model=args.model,
        base_url=args.base_url,
        theme=args.theme,
        border_style=args.border,
        text_style=args.text_style,
        image_protocol=args.image_protocol,
    )

    if not args.demo and (args.setup or prompt_text == "setup" or should_run_onboarding()):
        cfg = run_onboarding(cfg)
        if prompt_text == "setup":
            prompt_text = ""

    app = OpenUIViApp(config=cfg, demo_mode=args.demo)

    initial = args.demo if args.demo else prompt_text
    try:
        asyncio.run(app.run(initial))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
