"""Tests for Flow diagrams, CandlestickChart, and TodoList rendering."""

from __future__ import annotations

import unittest

from openui_vi.lang import evaluate_program, parse_program
from openui_vi.tui.ansi import strip_ansi
from openui_vi.tui.components import render_document


class DiagramAndRichComponentsTests(unittest.TestCase):
    def test_flow_candlestick_and_todolist_render(self) -> None:
        prog = """
root = Card([hdr, flow, candles, todos])
hdr = CardHeader("Architecture & Market", "Flow + Candlestick + TodoList")
flow = Flow([["web", "api", "cookie"], ["api", "db", "SQL"]], [["web", "Browser"], ["api", "API Server"], ["db", "Postgres"]], "LR")
candles = CandlestickChart(["D1", "D2", "D3"], [{ o: 100, h: 112, l: 96, c: 108 }, { o: 108, h: 115, l: 102, c: 104 }, { o: 104, h: 120, l: 103, c: 118 }])
todos = TodoList([TodoItem("Write tests", true), TodoItem("Ship viframe", false)])
"""
        ev = evaluate_program(parse_program(prog))
        self.assertIsNotNone(ev.root)
        blk, _ = render_document(ev, width=90, form_state={}, page_fields={}, validation_errors={})
        plain = "\n".join(strip_ansi(l) for l in blk.lines)
        self.assertIn("Browser", plain)
        self.assertIn("API Server", plain)
        self.assertIn("Postgres", plain)
        self.assertIn("Bullish", plain)
        self.assertIn("[✓] Write tests", plain)
        self.assertIn("[ ] Ship viframe", plain)
        self.assertEqual(len(blk.focusables), 2)


if __name__ == "__main__":
    unittest.main()
