"""Thin JSON-lines stdio bridge for the experimental viframe.nvim Neovim frontend."""

from __future__ import annotations

import asyncio
import json
import sys
from typing import Any

from .lang import evaluate_program, parse_program
from .skills import get_registry
from .tui.ansi import strip_ansi
from .tui.components import render_document
from .tui.image import ImageManager
from .tui.welcome import build_welcome_program, register_welcome_images


async def handle_json_request(req: dict[str, Any], width: int = 88) -> dict[str, Any]:
    """Process one JSON-line request and return a JSON-serializable render payload."""
    cmd = str(req.get("cmd") or "welcome").lower()
    mgr = ImageManager(protocol="none")
    reg = get_registry()

    if cmd == "welcome":
        register_welcome_images(mgr)
        prog = build_welcome_program(reg.list_skills())
        title = "welcome to viframe by openui"
    elif cmd == "prompt":
        text = str(req.get("text") or "").strip()
        skill = reg.match(text) if text else None
        if skill is not None:
            data = await skill.fetch(text)
            prog = skill.render(data)
            title = f"{skill.name} · {text[:32]}"
        else:
            prog = f'root = Card([Callout("info", "Prompt", {json.dumps(text or "(empty)")})])'
            title = "viframe"
    else:
        return {"type": "error", "message": f"Unknown cmd: {cmd}"}

    ev = evaluate_program(parse_program(prog))
    blk, _ = render_document(ev, width=max(40, width), form_state={}, page_fields={}, validation_errors={}, image_manager=mgr)
    plain_lines = [strip_ansi(l) for l in blk.lines]
    return {"type": "render", "title": title, "lines": plain_lines}


async def run_json_lines() -> int:
    """Read JSON-line commands from stdin and emit JSON-line render frames to stdout."""
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            sys.stdout.write(json.dumps({"type": "error", "message": str(exc)}) + "\n")
            sys.stdout.flush()
            continue
        if str(req.get("cmd") or "").lower() == "quit":
            break
        width = int(req.get("width") or 88)
        resp = await handle_json_request(req, width=width)
        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
        sys.stdout.flush()
    return 0
