"""Regression tests for SGR mouse wheel, UTF-8 key reading, URL security, and golden-frame sizes."""

from __future__ import annotations

import asyncio
import os
import unittest

from openui_vi.config import AppConfig
from openui_vi.skills.ttl_cache import http_get_text
from openui_vi.tools.scraper import fetch_webpage
from openui_vi.tui.ansi import strip_ansi, visible_len
from openui_vi.tui.app import OpenUIViApp
from openui_vi.tui.terminal import TerminalScreen


class TerminalAndSecurityTests(unittest.TestCase):
    def test_sgr_mouse_wheel_and_multibyte_utf8_read(self) -> None:
        r_fd, w_fd = os.pipe()
        try:
            scr = TerminalScreen()
            scr._fd = r_fd
            # Inject SGR wheel down, SGR wheel up, and UTF-8 emoji '🚀'
            os.write(w_fd, b"\x1b[<65;40;12M\x1b[<64;40;12M\xf0\x9f\x9a\x80")
            orig_isatty = os.isatty
            try:
                import sys

                sys.stdin.isatty = lambda: True  # type: ignore[method-assign]
                self.assertEqual(scr.read_key_nonblocking(timeout=0.05), "SCROLL_DOWN")
                self.assertEqual(scr.read_key_nonblocking(timeout=0.05), "SCROLL_UP")
                self.assertEqual(scr.read_key_nonblocking(timeout=0.05), "🚀")
            finally:
                sys.stdin.isatty = orig_isatty  # type: ignore[method-assign]
        finally:
            os.close(r_fd)
            os.close(w_fd)

    def test_mouse_wheel_scrolls_welcome_in_insert_mode(self) -> None:
        app = OpenUIViApp(config=AppConfig(image_protocol="none"))
        app.show_welcome()
        app.vim_mode = "INSERT"
        app.active_pane = "CHAT"
        app._handle_key("SCROLL_DOWN")
        self.assertEqual(app.scroll_y, 3)
        self.assertEqual(app.vim_mode, "INSERT")
        app._handle_key("SCROLL_UP")
        self.assertEqual(app.scroll_y, 0)

    def test_golden_frame_sizes_80x24_120x40_200x60(self) -> None:
        for cols, rows in ((80, 24), (120, 40), (200, 60)):
            with self.subTest(size=f"{cols}x{rows}"):
                captured: list[list[str]] = []
                app = OpenUIViApp(config=AppConfig(image_protocol="none"))
                app.screen.get_size = lambda c=cols, r=rows: (c, r)
                app.screen.render_frame = lambda lines, placements=None, force_full=False: captured.append(lines)
                app.show_welcome()
                app._render_ui()

                frame = captured[-1]
                self.assertEqual(len(frame), rows)
                for line in frame:
                    self.assertLessEqual(visible_len(line), cols)
                plain = "\n".join(strip_ansi(l) for l in frame)
                self.assertIn("welcome to viframe by openui", plain)

    def test_url_scheme_allowlist_blocks_file_and_ftp(self) -> None:
        res = asyncio.run(fetch_webpage("file:///etc/passwd"))
        self.assertIn("error", res)
        with self.assertRaises(ValueError):
            asyncio.run(http_get_text("ftp://example.com/file"))


if __name__ == "__main__":
    unittest.main()
