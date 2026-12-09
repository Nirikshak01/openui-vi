"""Tests for Phase 6 experimental Neovim JSON-lines stdio bridge."""

from __future__ import annotations

import asyncio
import unittest

from openui_vi.nvim_bridge import handle_json_request


class NvimBridgeTests(unittest.TestCase):
    def test_welcome_and_system_prompt_json_lines(self) -> None:
        w = asyncio.run(handle_json_request({"cmd": "welcome", "width": 80}))
        self.assertEqual(w["type"], "render")
        self.assertIn("welcome to viframe by openui", "\n".join(w["lines"]))

        s = asyncio.run(handle_json_request({"cmd": "prompt", "text": "system metrics", "width": 80}))
        self.assertEqual(s["type"], "render")
        self.assertIn("System Control Center", "\n".join(s["lines"]))


if __name__ == "__main__":
    unittest.main()
