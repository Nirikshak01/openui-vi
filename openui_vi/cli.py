"""CLI entry point for `openui-vi`."""

from __future__ import annotations

import argparse
import asyncio
import sys

from .config import DEFAULT_MODEL, AppConfig
from .nvim_bridge import run_json_lines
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
    p.add_argument(
        "--json-lines",
        action="store_true",
        help="Experimental JSON-lines stdio mode for viframe.nvim",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    prompt_text = " ".join(args.prompt).strip()

    if not prompt_text and not args.demo:
        prompt_text = ""

    if args.json_lines:
        return asyncio.run(run_json_lines())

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
