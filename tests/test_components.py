"""Snapshot and coverage tests for all OpenUI components, charts, and Vim focus navigation."""

from __future__ import annotations

import unittest

from openui_vi.demo import (
    DEMO_ANIME_PROGRAM,
    build_demo_anime_detail,
    build_demo_math_program,
    build_demo_ops_deploy_form,
    build_demo_ops_diagnostics,
    build_demo_ops_program,
)
from openui_vi.lang import evaluate_program, parse_program
from openui_vi.tui.ansi import strip_ansi, visible_len
from openui_vi.tui.components import render_document
from openui_vi.tui.image import ImageManager, make_demo_poster
from openui_vi.tui.markdown import highlight_code_line


class ComponentCoverageTests(unittest.TestCase):
    def test_full_library_render(self) -> None:
        prog = """
root = Stack([hdr, card, grid, charts_tabs, acc, steps, car, tbl, etbl, form, modal])
hdr = CardHeader("OpenUI-VI Showcase", "100% Spec Render")
$q = "alpha"
$open = true
$slide = 0
$slider = [40]
card = Card([TextContent("Body text", "default"), BoldText("Bold"), MarkDownRenderer("# MD Title\\n- item **one**\\n> quote"), Callout("success", "OK", "All systems nominal"), CodeBlock("python", "def solve(x): return x**2"), Progress("Build", 82, 100), Divider("Metrics"), EntityList([{ left: "CPU", right: "12%" }, { left: "RAM", right: "4.2 GB" }])])
grid = Grid([Metric("Users", "1,420", "+8%", "up"), Metric("Latency", "12ms", "-4ms", "down")], 2)
charts_tabs = Tabs([TabItem("line", "Line", [LineChart(["A", "B", "C", "D"], [Series("S1", [1, 4, 2, 7])])]), TabItem("bar", "Bar", [BarChart(["Q1", "Q2", "Q3"], [Series("Rev", [10, 25, 18])])]), TabItem("hbar", "HBar", [HorizontalBarChart(["Go", "Py"], [Series("Score", [80, 95])])]), TabItem("pie", "Pie", [PieChart(["Done", "Todo"], [70, 30])]), TabItem("scat", "Scatter", [ScatterChart([ScatterSeries("Pts", [Point(0, 1), Point(2, 5), Point(4, 3)])])])])
acc = Accordion([AccordionItem("s1", "Section One", [TagBlock([Tag("PASS", null, "sm", "success"), Tag("NEW", null, "sm", "info")])])])
steps = Steps([StepsItem("Step 1", "x^2 - 4 = 0 -> x = +-2")])
car = Carousel([[TextContent("Slide 1")], [TextContent("Slide 2")]])
tbl = Table([Col("Name", ["A", "B"]), Col("Action", [Button("Open", @DrillDown("A", "detail:A", "A"))])])
etbl = EditableTable("cfg", [{ type: "text", key: "k", header: "Key" }], [{ id: "row1", values: ["val1"] }])
form = Form("f1", Buttons([Button("Submit", @ToAssistant("go"))], "row"), [FormControl("Query", Input("q", "Search...", "text", { required: true }, $q)), FormControl("Env", Select("env", [SelectItem("prod", "Production"), SelectItem("dev", "Dev")])), FormControl("Agree", Checkbox("ok", "Confirm", true)), FormControl("Mode", RadioGroup("mode", [RadioItem("fast", "Fast"), RadioItem("deep", "Deep")])), FormControl("Scale", Slider("sc", "continuous", 0, 100, 5, [40], "Scale", null, $slider)), FormControl("Tags", Chips("tags", "multiple", [ChipItem("py", "Python"), ChipItem("vim", "Vim")]))])
modal = Modal("Confirm Modal", $open, [TextContent("Inside modal")])
"""
        parsed = parse_program(prog)
        ev = evaluate_program(parsed)
        self.assertIsNotNone(ev.root)
        blk, ctx = render_document(ev, width=90, form_state={}, page_fields={}, validation_errors={})
        plain = "\n".join(strip_ansi(l) for l in blk.lines)
        self.assertIn("OpenUI-VI Showcase", plain)
        self.assertIn("Users", plain)
        self.assertIn("Section One", plain)
        self.assertIn("Step 1", plain)
        self.assertIn("Slide 1/2", plain)
        self.assertIn("Editable Table: cfg", plain)
        self.assertEqual(len(ctx.modals), 1)
        self.assertEqual(ctx.modals[0].title, "Confirm Modal")
        self.assertGreaterEqual(len(blk.focusables), 10)

    def test_demo_programs_parse_and_render(self) -> None:
        mgr = ImageManager(protocol="halfblock")
        for url in ("demo://ops_cluster", "demo://frieren", "demo://fmab", "demo://steins", "demo://aot", "demo://jjk", "demo://cyberpunk"):
            mgr.register_local_image(url, make_demo_poster(url, (20, 30, 50), (120, 200, 255)))

        for prog in (
            build_demo_ops_program(),
            build_demo_ops_diagnostics(),
            build_demo_ops_deploy_form(),
            DEMO_ANIME_PROGRAM,
            build_demo_anime_detail("52991"),
            build_demo_math_program(),
        ):
            parsed = parse_program(prog)
            ev = evaluate_program(parsed)
            self.assertIsNotNone(ev.root)
            self.assertEqual(ev.errors, [])
            blk, _ = render_document(ev, width=100, form_state={}, page_fields={}, validation_errors={}, image_manager=mgr)
            self.assertGreater(len(blk.lines), 10)

    def test_code_highlight_no_ansi_corruption(self) -> None:
        sample = "local filtered = @Filter(services, 'name', 'contains', $filter)"
        hl = highlight_code_line(sample, "lua")
        self.assertEqual(strip_ansi(hl), sample)
        self.assertEqual(visible_len(hl), len(sample))
        self.assertNotIn("[38;2;", strip_ansi(hl))


if __name__ == "__main__":
    unittest.main()
