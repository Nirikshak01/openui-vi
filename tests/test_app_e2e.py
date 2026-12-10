"""Headless end-to-end tests for viframe split-pane layout, Vim modes, inspector, and Kitty occlusion."""

from __future__ import annotations

import asyncio
import unittest

from openui_vi.config import AppConfig
from openui_vi.tui.ansi import strip_ansi
from openui_vi.tui.app import OpenUIViApp


class AppEndToEndTests(unittest.TestCase):
    def test_ops_control_center_navigation_and_centered_images(self) -> None:
        async def _run() -> None:
            captured_frames: list[tuple[list[str], list]] = []
            cfg = AppConfig(image_protocol="kitty")
            app = OpenUIViApp(config=cfg, demo_mode="ops")
            app.screen.get_size = lambda: (132, 42)
            app.screen.render_frame = lambda lines, placements=None, force_full=False: captured_frames.append(
                (lines, placements or [])
            )

            app.launch_prompt("ops")
            assert app._stream_task is not None
            await app._stream_task

            app._render_ui()
            frame_txt = "\n".join(strip_ansi(l) for l in captured_frames[-1][0])
            self.assertIn("CHAT & TRACE", frame_txt)
            self.assertIn("OPENUI RENDER", frame_txt)
            self.assertIn("Service & System Control Center", frame_txt)
            self.assertIn("Streaming Render Pipeline", frame_txt)

            # Switch to "Media & UI Components" tab and verify Kitty image placement inside right pane
            ui_tab_idx = next(i for i, f in enumerate(app.focusables) if f.kind == "tab" and f.tab_value == "ui")
            app.focus_idx = ui_tab_idx
            app._handle_key("CR")
            app._render_ui()
            placements = captured_frames[-1][1]
            self.assertGreater(len(placements), 0)
            # Right pane starts after left_w (~46) + divider
            self.assertGreater(placements[0].screen_col, 46)

            # Open Modal and verify Guardrail #1 suppresses occluded Kitty image placement
            modal_btn_idx = next(i for i, f in enumerate(app.focusables) if "Modal" in f.label)
            app.focus_idx = modal_btn_idx
            app._handle_key("CR")
            app._render_ui()
            self.assertIsNotNone(app.active_modal)
            self.assertEqual(len(captured_frames[-1][1]), 0)

            # Close Modal with Esc
            app._handle_key("ESC")
            app._render_ui()
            self.assertIsNone(app.active_modal)
            self.assertGreater(len(captured_frames[-1][1]), 0)

            # Test Which-Key help (`?`), Source Inspector (`e`), and `:skills` command
            app._handle_key("?")
            app._render_ui()
            self.assertIn("Which-Key Help", "\n".join(strip_ansi(l) for l in captured_frames[-1][0]))
            app._handle_key("ESC")

            app._handle_key("e")
            app._render_ui()
            self.assertIn("Source & Data Inspector", "\n".join(strip_ansi(l) for l in captured_frames[-1][0]))
            app._handle_key("ESC")

            app._handle_key(":")
            for ch in "skills":
                app._handle_key(ch)
            app._handle_key("CR")
            app._render_ui()
            self.assertIn("Auto-Discovered Skills", "\n".join(strip_ansi(l) for l in captured_frames[-1][0]))

            # Pop navigation stack with Backspace
            app._handle_key("BS")
            self.assertEqual(len(app.stack), 0)

        asyncio.run(_run())

    def test_interactive_welcome_chat_box_and_opaque_bg(self) -> None:
        captured: list[list[str]] = []
        app = OpenUIViApp(config=AppConfig(image_protocol="none"))
        app.screen.get_size = lambda: (120, 36)
        app.screen.render_frame = lambda lines, placements=None, force_full=False: captured.append(lines)

        app.show_welcome()
        app.active_pane = "CHAT"
        app.vim_mode = "INSERT"
        app.chat_input = "hello viframe"
        app._render_ui()

        raw_frame = captured[-1]
        frame_txt = "\n".join(strip_ansi(l) for l in raw_frame)
        self.assertIn("welcome to viframe by openui", frame_txt)
        self.assertIn("Auto-Discovered Skills (8)", frame_txt)
        self.assertIn("VIframe - openui studio", frame_txt)
        self.assertIn("hello viframe", frame_txt)
        self.assertIn("INSERT", frame_txt)
        # Verify opaque #0d1017 background wraps body rows (preventing terminal transparency bleed)
        self.assertTrue(
            any(("\x1b[48;2;26;27;38m" in l or "\x1b[48;2;13;16;23m" in l) for l in raw_frame[2:-1])
        )

        # Pressing TAB in INSERT mode switches cleanly to UI pane in NORMAL mode
        app._handle_key("TAB")
        self.assertEqual(app.vim_mode, "NORMAL")
        self.assertEqual(app.active_pane, "UI")


if __name__ == "__main__":
    unittest.main()
