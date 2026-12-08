"""Headless end-to-end tests for OpenUIViApp Ops Control Center, centered panel, drill-downs, and modal occlusion."""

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
            app.screen.get_size = lambda: (120, 42)
            app.screen.render_frame = lambda lines, placements=None, force_full=False: captured_frames.append(
                (lines, placements or [])
            )

            app.launch_prompt("ops")
            assert app._stream_task is not None
            await app._stream_task

            app._render_ui()
            frame_txt = "\n".join(strip_ansi(l) for l in captured_frames[-1][0])
            self.assertIn("Service & System Control Center", frame_txt)
            self.assertIn("Streaming Render Pipeline", frame_txt)
            self.assertIn("╭", frame_txt)
            self.assertIn("╰", frame_txt)

            # Switch to "Media & UI Components" tab and verify Kitty image placement inside centered panel
            ui_tab_idx = next(i for i, f in enumerate(app.focusables) if f.kind == "tab" and f.tab_value == "ui")
            app.focus_idx = ui_tab_idx
            app._handle_key("CR")
            app._render_ui()
            placements = captured_frames[-1][1]
            self.assertGreater(len(placements), 0)
            # Centered panel left_pad for cols=120, panel_w=102 is 9 -> content starts >= 12
            self.assertGreaterEqual(placements[0].screen_col, 12)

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

            # Switch back to ops tab, click Run Diagnostics -> drill-down stack depth 1 -> Backspace pops
            ops_tab_idx = next(i for i, f in enumerate(app.focusables) if f.kind == "tab" and f.tab_value == "ops")
            app.focus_idx = ops_tab_idx
            app._handle_key("CR")
            app._render_ui()
            diag_idx = next(i for i, f in enumerate(app.focusables) if f.label == "Run Diagnostics")
            app.focus_idx = diag_idx
            app._handle_key("CR")
            self.assertEqual(len(app.stack), 1)
            assert app._stream_task is not None
            await app._stream_task
            app._render_ui()
            self.assertIn("Diagnostics Report", "\n".join(strip_ansi(l) for l in captured_frames[-1][0]))

            app._handle_key("BS")
            self.assertEqual(len(app.stack), 0)

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
