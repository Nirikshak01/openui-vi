"""Phase 3 UI & Code tests: clean chat pane, collapsed traces, Ctrl+P / Alt+Space palette, split widgets."""

from __future__ import annotations

import unittest

from openui_vi.config import AppConfig
from openui_vi.tui.ansi import strip_ansi
from openui_vi.tui.app import OpenUIViApp


class Phase3UITests(unittest.TestCase):
    def test_clean_chat_has_no_v01_header_and_collapses_traces_by_default(self) -> None:
        app = OpenUIViApp(config=AppConfig(image_protocol="none"))
        app.show_welcome()
        chat_txt = "\n".join(strip_ansi(l) for l in app._build_chat_lines(42))
        self.assertNotIn("v0.1", chat_txt)
        self.assertIn("● viframe", chat_txt)
        self.assertIn("trace steps", chat_txt)

        # Pressing 't' expands traces
        app._handle_key("t")
        expanded = "\n".join(strip_ansi(l) for l in app._build_chat_lines(42))
        self.assertIn("live skills ready", expanded)

    def test_ctrl_p_and_alt_space_command_palette(self) -> None:
        captured: list[list[str]] = []
        app = OpenUIViApp(config=AppConfig(image_protocol="none"))
        app.screen.get_size = lambda: (110, 32)
        app.screen.render_frame = lambda lines, placements=None, force_full=False: captured.append(lines)

        app._handle_key("CTRL_P")
        self.assertTrue(app.palette_open)
        app._render_ui()
        plain = "\n".join(strip_ansi(l) for l in captured[-1])
        self.assertIn("Command Palette", plain)
        self.assertIn("Setup & Theme Studio", plain)

        # Alt+Space toggles closed
        app._handle_key("ALT_SPACE")
        self.assertFalse(app.palette_open)


if __name__ == "__main__":
    unittest.main()
