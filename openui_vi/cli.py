"""CLI entry point for `openui-vi`."""

from __future__ import annotations

import argparse
import asyncio
import sys

from .config import DEFAULT_MODEL, AppConfig
from .tui.app import OpenUIViApp


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="openui-vi",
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
    p.add_argument("--model", default=DEFAULT_MODEL, help=f"OpenUI Gateway model (default: {DEFAULT_MODEL})")
    p.add_argument(
        "--image-protocol",
        choices=["auto", "kitty", "sixel", "halfblock", "none"],
        default="auto",
        help="Terminal image protocol override (default: auto)",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    prompt_text = " ".join(args.prompt).strip()

    if not prompt_text and not args.demo:
        prompt_text = "show live system metrics and top processes control center"

    cfg = AppConfig(model=args.model, image_protocol=args.image_protocol)
    app = OpenUIViApp(config=cfg, demo_mode=args.demo)

    initial = args.demo if args.demo else prompt_text
    try:
        asyncio.run(app.run(initial))
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
