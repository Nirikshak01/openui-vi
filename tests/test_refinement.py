"""Tests for Phase 4 multi-turn refinement via merge_statements/editMode and history stack."""

from __future__ import annotations

import unittest

from openui_vi.config import AppConfig
from openui_vi.lang import StreamingParser
from openui_vi.skills import get_registry
from openui_vi.tui.ansi import strip_ansi
from openui_vi.tui.app import OpenUIViApp


class MultiTurnRefinementTests(unittest.TestCase):
    def _load_anime_view(self, app: OpenUIViApp) -> None:
        skill = get_registry().get("anime")
        items = [
            {"id": str(i), "title": f"Anime {i}", "score": 9.0 - i * 0.1, "episodes": 12, "genres": ["Action"], "poster_url": ""}
            for i in range(1, 7)
        ]
        prog = skill.render({"source": "jikan.moe", "items": items})
        app.stream_parser = StreamingParser()
        app.stream_parser.push(prog, is_final=True)

    def test_only_top_5_and_make_it_bar_chart_with_undo_stack(self) -> None:
        captured: list[list[str]] = []
        app = OpenUIViApp(config=AppConfig(image_protocol="none"))
        app.screen.get_size = lambda: (120, 40)
        app.screen.render_frame = lambda lines, placements=None, force_full=False: captured.append(lines)
        self._load_anime_view(app)

        # Follow-up 1: "only top 2" via INSERT mode chat
        app.vim_mode = "INSERT"
        app.chat_input = "only top 2"
        app._handle_key("CR")
        self.assertEqual(len(app.stack), 1)
        self.assertIn("Anime 2", app.stream_parser.buffer)
        self.assertNotIn("Anime 3", app.stream_parser.buffer)

        # Follow-up 2: "make it a bar chart"
        app.vim_mode = "INSERT"
        app.chat_input = "make it a bar chart"
        app._handle_key("CR")
        self.assertEqual(len(app.stack), 2)
        self.assertIn("BarChart(", app.stream_parser.buffer)
        self.assertNotIn("Table(", app.stream_parser.buffer)

        app._render_ui()
        txt = "\n".join(strip_ansi(l) for l in captured[-1])
        self.assertIn("Anime 1", txt)

        # Undo with 'u' / Backspace pops back to top-2 view, then full 6-item view
        app._handle_key("u")
        self.assertEqual(len(app.stack), 1)
        self.assertIn("Table(", app.stream_parser.buffer)
        self.assertNotIn("Anime 3", app.stream_parser.buffer)

        app._handle_key("BS")
        self.assertEqual(len(app.stack), 0)
        self.assertIn("Anime 6", app.stream_parser.buffer)


if __name__ == "__main__":
    unittest.main()
