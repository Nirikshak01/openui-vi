"""Tests for Phase 2 chat pane stage animation, collapsible trace, and Callout error rendering."""

from __future__ import annotations

import unittest

from openui_vi.config import AppConfig
from openui_vi.tui.ansi import strip_ansi
from openui_vi.tui.app import ChatEntry, OpenUIViApp


class ChatAnimationTests(unittest.TestCase):
    def test_stage_transitions_and_spinner_animation(self) -> None:
        app = OpenUIViApp(config=AppConfig(image_protocol="none"))
        app.chat_log.append(ChatEntry(role="user", text="give me a latest anime update in this month"))
        app.chat_log.append(ChatEntry(role="assistant", text="", stage="thinking", traces=["Routing request..."]))
        app.is_streaming = True

        app._add_trace("Fetching AniList...")
        self.assertEqual(app.chat_log[-1].stage, "scraping anilist")

        app.spinner_idx = 0
        lines_f0 = "\n".join(strip_ansi(l) for l in app._build_chat_lines(40))
        self.assertIn("scraping anilist...", lines_f0)

        app.spinner_idx = 1
        lines_f1 = "\n".join(strip_ansi(l) for l in app._build_chat_lines(40))
        self.assertNotEqual(lines_f0, lines_f1)

        app._add_trace("thinking")
        self.assertEqual(app.chat_log[-1].stage, "thinking")
        app._add_trace("rendering")
        self.assertEqual(app.chat_log[-1].stage, "rendering")

    def test_collapsible_tool_trace_toggle_with_t(self) -> None:
        app = OpenUIViApp(config=AppConfig(image_protocol="none"))
        app.chat_log.append(
            ChatEntry(
                role="assistant",
                text="here is this week's top latest anime update list",
                traces=["Matched skill `anime`", "Fetching AniList...", "rendering"],
            )
        )
        expanded = "\n".join(strip_ansi(l) for l in app._build_chat_lines(44))
        self.assertIn("Fetching AniList...", expanded)

        app._handle_key("t")
        collapsed = "\n".join(strip_ansi(l) for l in app._build_chat_lines(44))
        self.assertIn("3 trace steps", collapsed)
        self.assertNotIn("Fetching AniList...", collapsed)

    def test_error_renders_as_openui_callout(self) -> None:
        captured: list[list[str]] = []
        app = OpenUIViApp(config=AppConfig(image_protocol="none"))
        app.screen.get_size = lambda: (120, 32)
        app.screen.render_frame = lambda lines, placements=None, force_full=False: captured.append(lines)
        app.error_message = "Network timeout while scraping AniList"
        app._render_ui()

        frame_txt = "\n".join(strip_ansi(l) for l in captured[-1])
        self.assertIn("Request Error", frame_txt)
        self.assertIn("Network timeout while scraping AniList", frame_txt)
        self.assertIn("┃", frame_txt)  # OpenUI Callout left bar


if __name__ == "__main__":
    unittest.main()
