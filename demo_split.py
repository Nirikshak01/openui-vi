"""Headless/interactive demo script: chat -> 'latest popular anime' -> trace -> poster grid -> expand code."""

from __future__ import annotations

import asyncio

from openui_vi.config import AppConfig
from openui_vi.tui.ansi import strip_ansi
from openui_vi.tui.app import OpenUIViApp


async def run_split_demo() -> None:
    frames: list[list[str]] = []
    app = OpenUIViApp(config=AppConfig(image_protocol="kitty"), demo_mode="anime")
    app.screen.get_size = lambda: (132, 40)
    app.screen.render_frame = lambda lines, placements=None, force_full=False: frames.append(lines)

    app.launch_prompt("give me latest popular anime")
    if app._stream_task:
        await app._stream_task
    app._render_ui()

    # Expand source inspector (`e`), capture, then collapse (`q`)
    app._handle_key("e")
    app._render_ui()
    inspector_txt = "\n".join(strip_ansi(l) for l in frames[-1])
    assert "Source & Data Inspector" in inspector_txt
    app._handle_key("q")
    app._render_ui()

    final_txt = "\n".join(strip_ansi(l) for l in frames[-1])
    print("viframe split-pane demo OK | lines:", len(frames[-1]), "| has CHAT & TRACE:", "CHAT & TRACE" in final_txt, "| has OPENUI RENDER:", "OPENUI RENDER" in final_txt)


if __name__ == "__main__":
    asyncio.run(run_split_demo())
