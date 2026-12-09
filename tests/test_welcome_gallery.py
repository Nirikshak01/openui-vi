"""Tests for Phase 1 welcome screen, component gallery snippets, and new components."""

from __future__ import annotations

import unittest

from openui_vi.config import AppConfig
from openui_vi.lang import evaluate_program, parse_program
from openui_vi.skills import get_registry
from openui_vi.tui.ansi import strip_ansi
from openui_vi.tui.app import OpenUIViApp
from openui_vi.tui.components import render_document
from openui_vi.tui.image import ImageManager
from openui_vi.tui.welcome import (
    GALLERY_SECTIONS,
    build_welcome_program,
    read_pyproject_version,
    register_welcome_images,
)


class WelcomeGalleryTests(unittest.TestCase):
    def test_every_gallery_snippet_parses_and_renders(self) -> None:
        mgr = ImageManager(protocol="halfblock")
        register_welcome_images(mgr)
        for name, snippet in GALLERY_SECTIONS:
            with self.subTest(snippet=name):
                parsed = parse_program(snippet)
                ev = evaluate_program(parsed)
                self.assertEqual(ev.errors, [], f"{name} had eval errors: {ev.errors}")
                self.assertIsNotNone(ev.root, f"{name} root was None")
                blk, ctx = render_document(
                    ev,
                    width=88,
                    form_state={},
                    page_fields={},
                    validation_errors={},
                    image_manager=mgr,
                )
                self.assertGreater(len(blk.lines), 0, f"{name} rendered 0 lines")
                if name == "modal_trigger":
                    self.assertEqual(len(ctx.modals), 0)
                if name == "image_cards":
                    plain = "\n".join(strip_ansi(l) for l in blk.lines)
                    self.assertIn("naruto", plain)
                    self.assertIn("anime details", plain)
                    self.assertIn("fight club", plain)
                    self.assertIn("movies details", plain)
                if name == "table_nested":
                    plain = "\n".join(strip_ansi(l) for l in blk.lines)
                    self.assertIn("alpha", plain)
                    self.assertIn("beta", plain)
                    self.assertIn("cpu", plain)
                    self.assertIn("mem", plain)
                if name == "quote":
                    plain = "\n".join(strip_ansi(l) for l in blk.lines)
                    self.assertIn("Burn the chat", plain)
                    self.assertIn("viframe", plain)

    def test_full_welcome_program_and_80x24_graceful(self) -> None:
        mgr = ImageManager(protocol="halfblock")
        register_welcome_images(mgr)
        ver = read_pyproject_version()
        prog = build_welcome_program(get_registry().list_skills(), version=ver)
        ev = evaluate_program(parse_program(prog))
        self.assertEqual(ev.errors, [])
        blk, _ = render_document(ev, width=76, form_state={}, page_fields={}, validation_errors={}, image_manager=mgr)
        plain = "\n".join(strip_ansi(l) for l in blk.lines)
        self.assertIn("welcome to viframe by openui", plain)
        self.assertIn(f"v{ver}", plain)
        self.assertIn("available components", plain)

    def test_components_command_and_scrolling_at_80x24(self) -> None:
        captured: list[list[str]] = []
        app = OpenUIViApp(config=AppConfig(image_protocol="none"))
        app.screen.get_size = lambda: (80, 24)
        app.screen.render_frame = lambda lines, placements=None, force_full=False: captured.append(lines)
        app.show_welcome()
        app._render_ui()

        app._handle_key(":")
        for ch in "components":
            app._handle_key(ch)
        app._handle_key("CR")
        app._render_ui()
        self.assertGreater(app.scroll_y, 0)
        self.assertEqual(app.active_pane, "UI")

        y0 = app.scroll_y
        app._handle_key("j")
        self.assertEqual(app.scroll_y, y0 + 1)
        app._handle_key("k")
        self.assertEqual(app.scroll_y, y0)
        app._handle_key("CTRL_D")
        self.assertGreater(app.scroll_y, y0)
        app._handle_key("g")
        app._handle_key("g")
        self.assertEqual(app.scroll_y, 0)
        app._handle_key("G")
        app._render_ui()
        self.assertGreater(app.scroll_y, 0)


if __name__ == "__main__":
    unittest.main()
