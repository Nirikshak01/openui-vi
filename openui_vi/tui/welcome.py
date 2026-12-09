"""Welcome screen and live OpenUI Lang 1.0 component gallery for viframe."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Any

from .image import ImageManager, make_demo_poster


def read_pyproject_version() -> str:
    """Read package version from pyproject.toml, falling back to 0.1.0."""
    root = Path(__file__).resolve().parents[2]
    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
            ver = data.get("project", {}).get("version")
            if ver:
                return str(ver)
        except Exception:
            pass
    return "0.1.0"


def register_welcome_images(image_manager: ImageManager) -> None:
    """Ensure sample ImageCard posters are registered for the welcome gallery."""
    posters = {
        "demo://naruto": ("NARUTO", (24, 28, 48), (253, 186, 116)),
        "demo://fight_club": ("FIGHT CLUB", (34, 18, 28), (252, 165, 165)),
    }
    for url, (title, bg, accent) in posters.items():
        if url not in image_manager._images:
            image_manager.register_local_image(url, make_demo_poster(title, bg, accent))


GALLERY_SECTIONS: list[tuple[str, str]] = [
    (
        "table_nested",
        """root = Table([Col("Widget", ["Nested List", "Nested Table"]), Col("List-in-Table", [List(["alpha", "beta"]), List(["one", "two"], "number")]), Col("Table-in-Table", [Table([Col("Key", ["cpu", "mem"]), Col("Val", ["12%", "4.2G"])]), Table([Col("Env", ["prod"]), Col("State", ["ok"])])])])""",
    ),
    (
        "list",
        """root = Stack([List(["Bullet item one", "Bullet item two"], "bullet"), ListBlock([ListItem("Ordered item", "with subtitle")], "number")])""",
    ),
    (
        "todolist",
        """root = TodoList([TodoItem("latest anime this month", true), TodoItem("bitcoin candlestick chart", false), TodoItem("explore :components gallery", false)])""",
    ),
    (
        "quote",
        """root = Quote("Burn the chat — render structured, interactive interfaces natively in your terminal.", "viframe · OpenUI Lang 1.0")""",
    ),
    (
        "code_box",
        """root = CodeBlock("python", "def render_ui(prog: str) -> str:\\n    # OpenUI Lang 1.0\\n    return f'root = Card([{prog}])'")""",
    ),
    (
        "flow",
        """root = Flow([["prompt", "skill", "route"], ["skill", "fetch", "API"], ["fetch", "ui", "render"]], [["prompt", "Prompt"], ["skill", "Skill"], ["fetch", "Data"], ["ui", "OpenUI"]], "LR")""",
    ),
    (
        "charts",
        """root = Stack([LineChart(["M1", "M2", "M3", "M4"], [Series("Line", [2, 6, 4, 9])]), AreaChart(["Q1", "Q2", "Q3", "Q4"], [Series("Area", [3, 5, 8, 7])]), ScatterChart([ScatterSeries("Pts", [Point(0, 1), Point(2, 5), Point(4, 3)])]), BarChart(["A", "B", "C"], [Series("Bar", [12, 24, 18])]), HorizontalBarChart(["Py", "Go"], [Series("HBar", [95, 80])]), PieChart(["Done", "Todo"], [72, 28]), CandlestickChart(["D1", "D2", "D3"], [{ o: 100, h: 112, l: 96, c: 108 }, { o: 108, h: 116, l: 104, c: 105 }, { o: 105, h: 120, l: 103, c: 118 }])])""",
    ),
    (
        "forms",
        """$gq = "openui"
$gok = true
$gsl = [50]
root = Form("g_form", Buttons([Button("Submit", @ToAssistant("submit gallery form"), "primary")], "row"), [FormControl("Input", Input("q", "Type here...", "text", null, $gq)), FormControl("Notes", TextArea("notes", "Multi-line notes...")), FormControl("Check", Checkbox("ok", "Enable live mode", true, $gok)), FormControl("Toggle", Toggle("tog", "Sync", true)), FormControl("Radio", RadioGroup("mode", [RadioItem("fast", "Fast"), RadioItem("deep", "Deep")])), FormControl("Select", Select("env", [SelectItem("prod", "Production"), SelectItem("dev", "Dev")])), FormControl("Slider", Slider("sc", "continuous", 0, 100, 10, [50], "Scale", null, $gsl)), FormControl("Chips", Chips("tags", "multiple", [ChipItem("py", "Python"), ChipItem("vim", "Vim")]))])""",
    ),
    (
        "modal_trigger",
        """$gmodal = false
root = Stack([Button("Open Sample Modal", @Set($gmodal, true), "primary"), Modal("Component Gallery Modal", $gmodal, [TextContent("Modal overlay rendered natively inside the terminal."), Callout("info", "Tip", "Press Esc to close this modal.")])])""",
    ),
    (
        "callout_status",
        """root = Stack([Callout("success", "System Ready", "59/59 OpenUI Lang 1.0 spec fixtures passing"), TagBlock([Tag("PASS", null, "sm", "success"), Tag("LIVE", null, "sm", "info"), Tag("WARN", null, "sm", "warning"), Tag("ERR", null, "sm", "danger")])])""",
    ),
    (
        "progress_stats",
        """root = Stack([Grid([Metric("Latency", "12ms", "-4ms", "down"), Metric("Conformance", "59/59", "100%", "up")], 2), Progress("Render Pipeline", 92, 100)])""",
    ),
    (
        "image_cards",
        """root = Grid([ImageCard("demo://naruto", "naruto", "anime details", Tag("ANIME", null, "sm", "info"), @DrillDown("Naruto", "anime", "naruto")), ImageCard("demo://fight_club", "fight club", "movies details", Tag("MOVIE", null, "sm", "warning"), @DrillDown("Fight Club", "movies", "fight_club"))], 2)""",
    ),
]


def build_welcome_program(skills: list[Any], version: str | None = None) -> str:
    """Build the full welcome + live component gallery OpenUI Lang 1.0 program."""
    ver = version or read_pyproject_version()
    rows_json = json.dumps(
        [{"name": s.name, "desc": s.description, "triggers": ", ".join(s.triggers[:3])} for s in skills]
    )
    return f"""$gq = "openui"
$gok = true
$gsl = [50]
$gmodal = false
root = Stack([hero, skills_div, sk_tbl, gal_div, tbl_sec, list_sec, todo_sec, quote_sec, code_sec, flow_sec, chart_sec, form_sec, modal_sec, callout_sec, stat_sec, img_sec])
hero = Hero("welcome to viframe by openui", "v{ver} · Zero-browser Vim Terminal OS · OpenUI Lang 1.0")
skills_div = Divider("Auto-Discovered Skills ({len(skills)})")
sk = {rows_json}
sk_tbl = Table([Col("Skill", sk.name), Col("Triggers", sk.triggers), Col("Capability", sk.desc)])
gal_div = Divider("available components")
tbl_sec = Card([CardHeader("Table (with nested List & Table)", "Multi-line cells render inline"), nested_tbl])
nested_tbl = Table([Col("Component", ["Nested List", "Nested Table"]), Col("List-in-Table", [List(["alpha", "beta"]), List(["one", "two"], "number")]), Col("Table-in-Table", [Table([Col("Key", ["cpu", "mem"]), Col("Val", ["12%", "4.2G"])]), Table([Col("Env", ["prod"]), Col("State", ["ok"])])])])
list_sec = Card([CardHeader("List & ListBlock", "Bulleted and numbered items"), List(["Bullet item one", "Bullet item two"], "bullet"), ListBlock([ListItem("Ordered item", "with subtitle")], "number")])
todo_sec = Card([CardHeader("TodoList (<Space> to toggle)", "Interactive checklist"), TodoList([TodoItem("latest anime this month", true), TodoItem("bitcoin candlestick chart", false), TodoItem("explore :components gallery", false)])])
quote_sec = Card([CardHeader("Quote", "Styled blockquote with attribution"), Quote("Burn the chat — render structured, interactive interfaces natively in your terminal.", "viframe · OpenUI Lang 1.0")])
code_sec = Card([CardHeader("CodeBlock", "Syntax-highlighted code box"), CodeBlock("python", "def render_ui(prog: str) -> str:\\n    # OpenUI Lang 1.0\\n    return f'root = Card([{{prog}}])'")])
flow_sec = Card([CardHeader("Flow / Diagram", "Box-drawing architecture graph"), Flow([["prompt", "skill", "route"], ["skill", "fetch", "API"], ["fetch", "ui", "render"]], [["prompt", "Prompt"], ["skill", "Skill"], ["fetch", "Data"], ["ui", "OpenUI"]], "LR")])
chart_sec = Card([CardHeader("Charts", "Line, Area, Scatter, Bar, HorizontalBar, Pie, Candlestick"), LineChart(["M1", "M2", "M3", "M4"], [Series("Line", [2, 6, 4, 9])]), AreaChart(["Q1", "Q2", "Q3", "Q4"], [Series("Area", [3, 5, 8, 7])]), ScatterChart([ScatterSeries("Pts", [Point(0, 1), Point(2, 5), Point(4, 3)])]), BarChart(["A", "B", "C"], [Series("Bar", [12, 24, 18])]), HorizontalBarChart(["Py", "Go"], [Series("HBar", [95, 80])]), PieChart(["Done", "Todo"], [72, 28]), CandlestickChart(["D1", "D2", "D3"], [{{ o: 100, h: 112, l: 96, c: 108 }}, {{ o: 108, h: 116, l: 104, c: 105 }}, {{ o: 105, h: 120, l: 103, c: 118 }}])])
form_sec = Card([CardHeader("Form Controls", "Input, TextArea, Checkbox, Toggle, Radio, Select, Slider, Chips"), Form("g_form", Buttons([Button("Submit", @ToAssistant("submit gallery form"), "primary")], "row"), [FormControl("Input", Input("q", "Type here...", "text", null, $gq)), FormControl("Notes", TextArea("notes", "Multi-line notes...")), FormControl("Check", Checkbox("ok", "Enable live mode", true, $gok)), FormControl("Toggle", Toggle("tog", "Sync", true)), FormControl("Radio", RadioGroup("mode", [RadioItem("fast", "Fast"), RadioItem("deep", "Deep")])), FormControl("Select", Select("env", [SelectItem("prod", "Production"), SelectItem("dev", "Dev")])), FormControl("Slider", Slider("sc", "continuous", 0, 100, 10, [50], "Scale", null, $gsl)), FormControl("Chips", Chips("tags", "multiple", [ChipItem("py", "Python"), ChipItem("vim", "Vim")]))])])
modal_sec = Card([CardHeader("Modal Trigger", "Opens floating overlay"), Button("Open Sample Modal", @Set($gmodal, true), "primary"), Modal("Component Gallery Modal", $gmodal, [TextContent("Modal overlay rendered natively inside the terminal."), Callout("info", "Tip", "Press Esc to close this modal.")])])
callout_sec = Card([CardHeader("Callout & Status Tags", "Semantic alerts and badges"), Callout("success", "System Ready", "59/59 OpenUI Lang 1.0 spec fixtures passing"), TagBlock([Tag("PASS", null, "sm", "success"), Tag("LIVE", null, "sm", "info"), Tag("WARN", null, "sm", "warning"), Tag("ERR", null, "sm", "danger")])])
stat_sec = Card([CardHeader("Progress & Stat Tiles", "Metrics and completion bars"), Grid([Metric("Latency", "12ms", "-4ms", "down"), Metric("Conformance", "59/59", "100%", "up")], 2), Progress("Render Pipeline", 92, 100)])
img_sec = Card([CardHeader("Image Cards", "Poster + title + subtitle"), Grid([ImageCard("demo://naruto", "naruto", "anime details", Tag("ANIME", null, "sm", "info"), @DrillDown("Naruto", "anime", "naruto")), ImageCard("demo://fight_club", "fight club", "movies details", Tag("MOVIE", null, "sm", "warning"), @DrillDown("Fight Club", "movies", "fight_club"))], 2)])"""
