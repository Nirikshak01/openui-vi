"""Tests for openui-vi v2 features: config, onboarding, themes, appearance, Flow, and new skills."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from openui_vi.config import AppConfig, load_user_config, save_user_config
from openui_vi.lang import parse_program
from openui_vi.onboarding import render_setup_frame, run_onboarding
from openui_vi.skills import get_registry
from openui_vi.tui import components
from openui_vi.tui.ansi import apply_theme, strip_ansi
from openui_vi.tui.diagrams import render_flow_diagram
from openui_vi.tui.themes import THEME_NAMES


class V2FeaturesTests(unittest.TestCase):
    def setUp(self) -> None:
        self._old_cfg = os.environ.get("OPENUI_VI_CONFIG")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["OPENUI_VI_CONFIG"] = str(Path(self._tmp.name) / "config.json")

    def tearDown(self) -> None:
        if self._old_cfg is None:
            os.environ.pop("OPENUI_VI_CONFIG", None)
        else:
            os.environ["OPENUI_VI_CONFIG"] = self._old_cfg
        self._tmp.cleanup()
        apply_theme("tokyo-night", border_style="rounded", text_style="crisp")

    def test_config_persistence_and_env_override(self) -> None:
        save_user_config(
            {
                "profile_name": "Jasmin",
                "api_key": "sk-saved-123",
                "base_url": "https://custom.example/v1",
                "model": "gpt-4o-mini",
                "theme": "catppuccin",
                "border_style": "sharp",
                "text_style": "airy",
            }
        )
        loaded = load_user_config()
        self.assertEqual(loaded["profile_name"], "Jasmin")
        self.assertEqual(loaded["theme"], "catppuccin")

        cfg = AppConfig.from_sources()
        self.assertEqual(cfg.profile_name, "Jasmin")
        self.assertEqual(cfg.get_api_key(), "sk-saved-123")
        self.assertEqual(cfg.base_url, "https://custom.example/v1")
        self.assertEqual(cfg.model, "gpt-4o-mini")
        self.assertEqual(cfg.border_style, "sharp")

        # Env export overrides saved config
        os.environ["OPENUI_MODEL"] = "claude-sonnet"
        try:
            cfg2 = AppConfig.from_sources()
            self.assertEqual(cfg2.model, "claude-sonnet")
        finally:
            os.environ.pop("OPENUI_MODEL", None)

    def test_onboarding_wizard_saves_profile(self) -> None:
        answers = iter(["Jasmin", "https://openrouter.ai/api/v1", "gemini-2.5-flash", "tokyo-night", "rounded"])
        out_lines: list[str] = []
        cfg = run_onboarding(
            input_fn=lambda _p: next(answers),
            secret_fn=lambda _p: "sk-test-xyz",
            output_fn=out_lines.append,
        )
        self.assertEqual(cfg.profile_name, "Jasmin")
        self.assertEqual(cfg.get_api_key(), "sk-test-xyz")
        self.assertEqual(cfg.base_url, "https://openrouter.ai/api/v1")
        self.assertEqual(cfg.model, "gemini-2.5-flash")
        self.assertEqual(cfg.theme, "tokyo-night")
        self.assertEqual(cfg.border_style, "rounded")

    def test_theme_and_border_style_switching(self) -> None:
        apply_theme("tokyo-night", border_style="rounded", text_style="crisp")
        prog = 'root = Card([CardHeader("Title", "Sub"), TextContent("Hello")])'
        parsed = parse_program(prog)
        from openui_vi.lang import evaluate_program

        ev = evaluate_program(parsed)
        blk_round, _ = components.render_document(ev, 60, {}, {}, {}, {})
        joined_round = "\n".join(strip_ansi(l) for l in blk_round.lines)
        self.assertIn("╭", joined_round)

        apply_theme("gruvbox", border_style="sharp", text_style="airy")
        blk_sharp, _ = components.render_document(ev, 60, {}, {}, {}, {})
        joined_sharp = "\n".join(strip_ansi(l) for l in blk_sharp.lines)
        self.assertIn("┌", joined_sharp)
        self.assertNotIn("╭", joined_sharp)

    def test_orthogonal_branching_flow_diagram(self) -> None:
        edges = [
            ["Browser", "API", "cookie"],
            ["API", "Store", "get/set"],
            ["API", "Postgres", "SQL"],
        ]
        nodes = [
            ["Browser", "Browser"],
            ["API", "API server"],
            ["Store", "session store?"],
            ["Postgres", "Postgres"],
        ]
        lines = render_flow_diagram([edges, nodes], width=90)
        plain = "\n".join(strip_ansi(l) for l in lines)
        self.assertIn("Browser", plain)
        self.assertIn("API server", plain)
        self.assertIn("session store?", plain)
        self.assertIn("Postgres", plain)
        self.assertIn("►", plain)
        self.assertTrue("╰" in plain or "├" in plain or "┬" in plain)

    def test_new_skills_registered_and_render_valid_openui(self) -> None:
        reg = get_registry()
        self.assertIsNotNone(reg.get("hackernews"))
        self.assertIsNotNone(reg.get("git"))

        hn = reg.get("hackernews")
        assert hn is not None
        hn_prog = hn.render(
            {
                "items": [
                    {"title": "OpenUI Terminal OS", "domain": "github.com", "score": 320, "comments": 45, "url": "https://example.com"}
                ]
            }
        )
        self.assertIn("Card(", hn_prog)
        self.assertIn("BarChart(", hn_prog)

        git_sk = reg.get("git")
        assert git_sk is not None
        git_prog = git_sk.render(
            {
                "branch": "main",
                "changed": [],
                "commits": [{"hash": "abc1234", "author": "Jasmin", "when": "1m ago", "subject": "feat: v2"}],
            }
        )
        self.assertIn("Git Workspace (main)", git_prog)

    def test_centered_setup_studio_renders_live_preview_and_all_themes(self) -> None:
        self.assertGreaterEqual(len(THEME_NAMES), 8)
        for theme in ("tokyo-night", "dracula", "kanagawa", "rose-pine"):
            lines = render_setup_frame(
                cols=110,
                rows=34,
                fields={
                    "profile_name": "Jasmin",
                    "api_key": "sk-secret",
                    "base_url": "https://api.thesys.dev/v1",
                    "model": "google/gemini-3.6-flash-free",
                    "theme": theme,
                    "border_style": "rounded",
                    "text_style": "vibrant",
                },
                cursor_idx=4,
                editing_text=False,
            )
            self.assertEqual(len(lines), 34)
            plain = "\n".join(strip_ansi(l) for l in lines)
            self.assertIn("Setup & Theme Studio", plain)
            self.assertIn("Live Theme Preview", plain)
            self.assertIn(theme, plain)
            self.assertNotIn("sk-secret", plain)


if __name__ == "__main__":
    unittest.main()
