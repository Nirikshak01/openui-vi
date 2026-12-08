"""Tests for math solver, system metrics, tool router, and prompt builder."""

from __future__ import annotations

import asyncio
import unittest

from openui_vi.prompt import build_system_prompt
from openui_vi.tools.math_engine import solve_and_plot
from openui_vi.tools.router import execute_tool
from openui_vi.tools.system import get_system_metrics


class ToolEngineTests(unittest.TestCase):
    def test_cubic_equation_solve_and_plot(self) -> None:
        res = solve_and_plot("x^3 - 6x^2 + 11x - 6 = 0")
        self.assertEqual(res["roots"], [1.0, 2.0, 3.0])
        self.assertGreaterEqual(len(res["steps"]), 2)
        self.assertGreaterEqual(len(res["plot"]["values"]), 10)

    def test_quadratic_equation_solve(self) -> None:
        res = solve_and_plot("x^2 - 5x + 6 = 0")
        self.assertEqual(res["roots"], [2.0, 3.0])

    def test_system_metrics(self) -> None:
        m = get_system_metrics(top_n=4)
        self.assertGreaterEqual(m["cpu_count"], 1)
        self.assertIn("memory", m)
        self.assertIn("processes", m)

    def test_async_tool_router_math(self) -> None:
        res = asyncio.run(execute_tool("solve_and_plot", {"expression": "x^2 - 9 = 0"}))
        self.assertEqual(res["roots"], [-3.0, 3.0])

    def test_system_prompt_has_tools_and_edit_mode(self) -> None:
        p1 = build_system_prompt(edit_mode=False)
        self.assertIn("fetch_top_anime", p1)
        self.assertIn("@DrillDown", p1)
        p2 = build_system_prompt(edit_mode=True)
        self.assertIn("Incremental Edit Mode", p2)


if __name__ == "__main__":
    unittest.main()
