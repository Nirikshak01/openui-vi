"""Offline streaming OpenUI Lang 1.0 demos (--demo ops [default] | anime | math)."""

from __future__ import annotations

import asyncio
import json
from typing import Any, Callable

from .tools.math_engine import solve_and_plot
from .tools.system import get_system_metrics
from .tui.image import ImageManager, make_demo_poster

DEMO_ANIME_PROGRAM = """
root = Stack([hdr, controls, tabs])
hdr = CardHeader("Top Popular Anime — Live TUI Control Center", "Press Tab/j/k to navigate, <CR> on any card for full Drill-Down, / to refine")
$search = ""
$genre = "All"
$sort_by = "score"
anime_list = [
  { id: "52991", title: "Frieren: Beyond Journey's End", score: 9.31, eps: "28", genre: "Adventure", studio: "Madhouse", year: 2023, poster: "demo://frieren", synopsis: "An immortal elven mage embarks on a quiet journey northward to understand humanity and honor fallen companions." },
  { id: "5114", title: "Fullmetal Alchemist: Brotherhood", score: 9.10, eps: "64", genre: "Action", studio: "Bones", year: 2009, poster: "demo://fmab", synopsis: "Two alchemist brothers search for the Philosopher's Stone after a forbidden transmutation costs them dearly." },
  { id: "9253", title: "Steins;Gate", score: 9.07, eps: "24", genre: "Sci-Fi", studio: "White Fox", year: 2011, poster: "demo://steins", synopsis: "An eccentric scientist accidentally invents a microwave that sends text messages into the past, triggering timeline chaos." },
  { id: "38524", title: "Attack on Titan Final Season", score: 8.95, eps: "16", genre: "Action", studio: "MAPPA", year: 2021, poster: "demo://aot", synopsis: "Across the sea, Marley and Paradis collide in an intense battle over freedom, memory, and survival." },
  { id: "51009", title: "Jujutsu Kaisen Season 2", score: 8.80, eps: "23", genre: "Action", studio: "MAPPA", year: 2023, poster: "demo://jjk", synopsis: "Gojo's past and the catastrophic Shibuya Incident test every sorcerer to the breaking point." },
  { id: "37991", title: "Cyberpunk: Edgerunners", score: 8.61, eps: "10", genre: "Sci-Fi", studio: "Trigger", year: 2022, poster: "demo://cyberpunk", synopsis: "A street kid fights to survive in Night City by becoming a mercenary outlaw known as an edgerunner." }
]
by_genre = $genre == "All" ? anime_list : @Filter(anime_list, "genre", "==", $genre)
filtered = @Filter(by_genre, "title", "contains", $search)
sorted = @Sort(filtered, $sort_by, "desc")
controls = Stack([in_q, sel_g, btn_reset], "row", "m")
in_q = Input("search", "Filter anime title...", "text", null, $search)
sel_g = Select("genre", [SelectItem("All", "All Genres"), SelectItem("Action", "Action"), SelectItem("Sci-Fi", "Sci-Fi"), SelectItem("Adventure", "Adventure")], "Genre", null, $genre)
btn_reset = Button("Reset Filters", @Reset($search, $genre), "secondary")
tabs = Tabs([tab_cards, tab_table, tab_chart])
tab_cards = TabItem("cards", "Poster Cards", [kpis, cards_grid])
kpis = Grid([Metric("Matching", @Count(sorted), $genre, "up"), Metric("Avg Score", @Round(@Avg(sorted.score), 2), "MAL", "up"), Metric("Top Score", @Max(sorted.score), "Peak", "up")], 3)
cards_grid = @Count(sorted) > 0 ? VisualCardBlock(@Each(sorted, "a", VisualCardItem(a.id, Image(a.title, a.poster), BoldText(a.title + " (" + a.score + ")"), Tag(a.genre, null, "sm", "info"))), "grid", true, @DrillDown("Anime Detail", "anime_detail")) : Callout("warning", "No Anime Matched", "Clear the search filter above.")
tab_table = TabItem("table", "Rankings Table", [tbl])
tbl = Table([Col("Title", sorted.title), Col("Score", sorted.score), Col("Eps", sorted.eps), Col("Genre", @Each(sorted, "a", Tag(a.genre, null, "sm", "info"))), Col("Inspect", @Each(sorted, "a", Button("View", @DrillDown(a.title, "anime_detail:" + a.id, a.id), "secondary")))])
tab_chart = TabItem("chart", "Score Chart", [BarChart(sorted.title, [Series("Rating", sorted.score)])])
"""


def register_demo_images(img_mgr: ImageManager) -> None:
    posters = {
        "demo://ops_cluster": ("Cluster Telemetry", (22, 26, 36), (147, 197, 253)),
        "demo://frieren": ("Frieren", (28, 42, 68), (125, 207, 255)),
        "demo://fmab": ("FMA: Brotherhood", (62, 24, 30), (247, 118, 142)),
        "demo://steins": ("Steins;Gate", (32, 34, 52), (187, 154, 247)),
        "demo://aot": ("Attack on Titan", (44, 36, 28), (224, 175, 104)),
        "demo://jjk": ("Jujutsu Kaisen", (24, 36, 48), (158, 206, 106)),
        "demo://cyberpunk": ("Edgerunners", (58, 20, 64), (255, 198, 64)),
    }
    for url, (title, bg, fg) in posters.items():
        img_mgr.register_local_image(url, make_demo_poster(title, bg, fg))


def build_demo_ops_program() -> str:
    """Flagship clean dark Service & System Control Center with real host telemetry + full UI showcase."""
    m = get_system_metrics(top_n=6)
    mem = m["memory"]
    disk = m["disk"]
    procs = m["processes"]
    proc_json = json.dumps(procs)
    host_sub = f"{m['hostname']}  ·  {m['os']}  ·  Load {m['load_avg'][0]}  ·  {m['timestamp']}"
    return f"""
root = Card([hdr, tabs])
hdr = CardHeader("OpenUI · Service & System Control Center", {json.dumps(host_sub)})
$filter = ""
$strict = true
$env = "production"
$show_modal = false
$slider_limit = [80]
services = [
  {{ name: "openui-gateway", region: "us-east", status: "healthy", latency: "42ms", rps: 1240 }},
  {{ name: "sse-parser", region: "local", status: "healthy", latency: "1ms", rps: 4820 }},
  {{ name: "tui-renderer", region: "terminal", status: "healthy", latency: "4ms", rps: 2150 }},
  {{ name: "image-pipeline", region: "kitty", status: "warning", latency: "18ms", rps: 640 }},
  {{ name: "form-validator", region: "local", status: "healthy", latency: "2ms", rps: 1930 }}
]
filtered = @Filter(services, "name", "contains", $filter)
procs = {proc_json}
tabs = Tabs([tab_ops, tab_telemetry, tab_components])

tab_ops = TabItem("ops", "Service Control", [kpis, prog, div1, controls, tbl, div2, code, actions])
kpis = Grid([stat1, stat2, stat3], 3)
stat1 = Metric("Matching Nodes", "" + @Count(filtered), $env, "up")
stat2 = Metric("Host Memory", {json.dumps(f"{mem['percent']}%")}, {json.dumps(f"{mem['used_mb']}/{mem['total_mb']} MB")}, "neutral")
stat3 = Metric("Spec Coverage", "59 / 59", "+100% OpenUI 1.0", "up")
prog = Progress("Streaming Render Pipeline", 100, 100)
div1 = Divider("Reactive Filters & Live Table")
controls = Stack([filter_in, env_sel, strict_chk], "row", "m")
filter_in = Input("filter", "Filter services (e.g. sse)...", "text", null, $filter)
env_sel = Select("env", [SelectItem("production", "production"), SelectItem("staging", "staging"), SelectItem("local", "local")], "Environment", null, $env)
strict_chk = Checkbox("strict", "Strict Spec Mode", true, $strict)
tbl = @Count(filtered) > 0 ? Table([Col("Service", filtered.name), Col("Runtime", filtered.region), Col("Latency", filtered.latency), Col("Health", @Each(filtered, "s", Tag(s.status, null, "sm", s.status == "healthy" ? "success" : "warning")))]) : Callout("warning", "No Matching Services", "Clear or update the filter input above.")
div2 = Divider("Inspect & Actions")
code = CodeBlock("lua", "-- Reactive OpenUI Lang runs natively in terminal\\nlocal filtered = @Filter(services, 'name', 'contains', $filter)")
actions = Buttons([btn_diag, btn_form, btn_reset], "row")
btn_diag = Button("Run Diagnostics", @ToAssistant("Run diagnostics", {{ scene: "ops_diag" }}), "primary")
btn_form = Button("Open Deploy Form", @ToAssistant("Open deploy form", {{ scene: "ops_form" }}), "secondary")
btn_reset = Button("Reset Filter", Action([@Reset($filter, $env), @Set($strict, true)]), "secondary")

tab_telemetry = TabItem("telemetry", "Host Telemetry & Charts", [host_bars, div_proc, proc_tbl, proc_chart, lat_chart])
host_bars = Stack([Progress("System RAM Usage", {mem['percent']}, 100), Progress("Root Disk Usage", {disk['percent']}, 100)], "column", "s")
div_proc = Divider("Top Active Processes (Live /proc)")
proc_tbl = Table([Col("PID", procs.pid), Col("Process", procs.name), Col("CPU %", procs.cpu), Col("RAM MB", procs.rss_mb)])
proc_chart = HorizontalBarChart(procs.name, [Series("CPU %", procs.cpu)])
lat_chart = LineChart(["10s", "8s", "6s", "4s", "2s", "now"], [Series("Gateway ms", [48, 44, 41, 45, 43, 42]), Series("Render ms", [6, 5, 4, 5, 4, 4])])

tab_components = TabItem("ui", "Media & UI Components", [media_row, div_acc, acc, steps_blk, modal_btn, modal_win])
media_row = Stack([Image("Cluster Telemetry Preview", "demo://ops_cluster"), EntityList([{{ left: "CPU Cores", right: "{m['cpu_count']}" }}, {{ left: "Uptime", right: "{m['uptime_hours']}h" }}, {{ left: "Disk Free", right: "{round(disk['total_gb'] - disk['used_gb'], 1)} GB" }}, {{ left: "Strict Mode", right: $strict ? "Enabled" : "Relaxed" }}])], "row", "m")
div_acc = Divider("Interactive Controls")
acc = Accordion([AccordionItem("sl", "Alert Thresholds & Rollout Steps", [Slider("limit", "continuous", 10, 100, 5, [80], "CPU Alert %", null, $slider_limit)])])
steps_blk = Steps([StepsItem("1. Stream Parse", "Incremental OpenUI Lang 1.0 AST"), StepsItem("2. Layout & Charts", "Bounded dark card + Braille/Block charts"), StepsItem("3. Native Media", "Aspect-preserved Kitty / Sixel / Half-block")])
modal_btn = Button("Inspect Node Summary Modal", @Set($show_modal, true), "secondary")
modal_win = Modal("Node Health Summary", $show_modal, [Callout("success", "All Systems Operational", "Zero parser errors across 59/59 OpenUI 1.0 fixtures."), Button("Close Modal", @Set($show_modal, false), "primary")])
"""


def build_demo_ops_diagnostics() -> str:
    m = get_system_metrics(top_n=4)
    return f"""
root = Card([hdr, callout, facts, lst, div1, actions])
hdr = CardHeader("Diagnostics Report", "Generated from @ToAssistant action callback  ·  Press Backspace or u to return")
callout = Callout("success", "All Core Subsystems Verified", "Streaming parser (59/59 spec fixtures), aspect-safe image pipeline, and live /proc telemetry passed.")
facts = EntityList([{{ left: "Hostname", right: {json.dumps(m['hostname'])} }}, {{ left: "Memory Used", right: {json.dumps(f"{m['memory']['used_mb']} / {m['memory']['total_mb']} MB")} }}, {{ left: "Load Average", right: {json.dumps(', '.join(str(x) for x in m['load_avg']))} }}])
lst = ListBlock([item1, item2, item3], "number")
item1 = ListItem("Incremental Auto-Closer", "Unclosed strings and nested brackets close cleanly per chunk", null, "Deploy Form", @ToAssistant("Open deploy form", {{ scene: "ops_form" }}))
item2 = ListItem("Zero-Flicker Synchronized Compositor", "Uses \\\\x1b[?2026h line-diffed frames with Kitty/Sixel occlusion guard")
item3 = ListItem("Vim Navigation Stack", "Supports Tab/j/k, gg/G, Ctrl-d/u, /, r, and Backspace history pop")
div1 = Divider("Next")
actions = Buttons([Button("Back to Control Center", @ToAssistant("back"), "primary"), Button("Open Deploy Form", @ToAssistant("Open deploy form", {{ scene: "ops_form" }}), "secondary")], "row")
"""


def build_demo_ops_deploy_form() -> str:
    return """
root = Card([hdr, form])
hdr = CardHeader("Deploy Configuration", "Test Form Validation + @ToAssistant Submission  ·  Backspace/u to go back")
$service = "openui-gateway"
$owner_email = ""
$target = "edge"
$confirm = true
form = Form("deploy_config", Buttons([submit_btn, back_btn], "row"), [f_service, f_email, f_target, f_confirm])
f_service = FormControl("Service Name", Input("service", "e.g. openui-gateway", "text", { required: true, minLength: 3 }, $service), "Required, min 3 chars")
f_email = FormControl("Maintainer Email", Input("email", "you@company.dev", "email", { required: true, email: true }, $owner_email), "Validated before submit")
f_target = FormControl("Target Cluster", Select("target", [SelectItem("edge", "Global Edge"), SelectItem("us-east", "US East"), SelectItem("eu-west", "EU West")], "Choose cluster", null, $target))
f_confirm = FormControl("Safety Check", Checkbox("confirm", "Verify zero-downtime rollout", true, $confirm))
submit_btn = Button("Submit Deployment", @ToAssistant("Deploy service", { scene: "ops_deployed" }), "primary")
back_btn = Button("Back to Control Center", @ToAssistant("back"), "secondary")
"""


def build_demo_ops_deployed(form_state: dict[str, Any]) -> str:
    fs = form_state.get("deploy_config", {})
    svc = (fs.get("service") or {}).get("value") or "openui-gateway"
    email = (fs.get("email") or {}).get("value") or "maintainer@company.dev"
    target = (fs.get("target") or {}).get("value") or "edge"
    payload_preview = json.dumps({"service": svc, "email": email, "cluster": target, "status": "queued"}, indent=2)
    return f"""
root = Card([hdr, callout, kpis, code, actions])
hdr = CardHeader("Deployment Triggered", "Validated form state received via OpenUI ActionEvent")
callout = Callout("success", {json.dumps(f"Queued {svc}")}, {json.dumps(f"Confirmation sent to {email} for cluster {target}.")})
kpis = Grid([Metric("Service", {json.dumps(str(svc))}, "queued", "up"), Metric("Cluster", {json.dumps(str(target))}, "active", "neutral")], 2)
code = CodeBlock("json", {json.dumps(payload_preview)})
actions = Buttons([Button("Back to Control Center", @ToAssistant("ops"), "primary")], "row")
"""


def build_demo_anime_detail(item_id: str = "52991") -> str:
    catalog = {
        "52991": ("Frieren: Beyond Journey's End", "Sousou no Frieren", "9.31", "28", "Madhouse", "Adventure, Drama, Fantasy", "demo://frieren", "An immortal elven mage embarks on a quiet journey northward to understand humanity and honor fallen companions from the Hero's Party."),
        "5114": ("Fullmetal Alchemist: Brotherhood", "Hagane no Renkinjutsushi", "9.10", "64", "Bones", "Action, Adventure, Drama", "demo://fmab", "Two alchemist brothers search for the Philosopher's Stone to restore their bodies after a forbidden human transmutation."),
        "9253": ("Steins;Gate", "Steins;Gate", "9.07", "24", "White Fox", "Sci-Fi, Thriller", "demo://steins", "An eccentric lab founder discovers a way to send D-Mails back in time, fighting SERN to save the people he loves."),
        "38524": ("Attack on Titan Final Season", "Shingeki no Kyojin", "8.95", "16", "MAPPA", "Action, Drama", "demo://aot", "Four years after reaching the sea, Marley and Paradis clash in the decisive war for humanity's future."),
        "51009": ("Jujutsu Kaisen Season 2", "Jujutsu Kaisen", "8.80", "23", "MAPPA", "Action, Supernatural", "demo://jjk", "Flashbacks to Gojo and Geto's school days lead directly into the high-stakes Shibuya Incident."),
        "37991": ("Cyberpunk: Edgerunners", "Cyberpunk: Edgerunners", "8.61", "10", "Studio Trigger", "Sci-Fi, Action", "demo://cyberpunk", "In Night City's chrome-soaked underworld, David Martinez risks cyberpsychosis to protect Lucy."),
    }
    row = catalog.get(str(item_id), catalog["52991"])
    title, jp, score, eps, studio, genres, poster, syn = row
    return f"""
root = Card([hdr, hero, div1, syn_box, actions])
hdr = CardHeader({json.dumps(title)}, {json.dumps(jp + "  •  Press Backspace or u to go back")})
hero = Stack([poster_img, stats_col], "row", "m")
poster_img = Image({json.dumps(title)}, {json.dumps(poster)})
stats_col = Stack([kpis, facts], "column", "s")
kpis = Grid([Metric("MAL Score", {json.dumps(score)}, "Top Ranked", "up"), Metric("Episodes", {json.dumps(eps)}, "Completed", "neutral")], 2)
facts = EntityList([{{ left: "Studio", right: {json.dumps(studio)} }}, {{ left: "Genres", right: {json.dumps(genres)} }}, {{ left: "MAL ID", right: {json.dumps(str(item_id))} }}])
div1 = Divider("Synopsis")
syn_box = Callout("info", "Story Overview", {json.dumps(syn)})
actions = Buttons([Button("Copy Title", @CopyToClipboard({json.dumps(title)}), "primary"), Button("Back to List", @ToAssistant("back"), "secondary")], "row")
"""


def build_demo_math_program(expr: str = "x^3 - 6x^2 + 11x - 6 = 0") -> str:
    res = solve_and_plot(expr)
    roots = res.get("roots", [])
    steps = res.get("steps", [])
    plot = res.get("plot", {})
    labels = json.dumps(plot.get("labels", []))
    values = json.dumps(plot.get("values", []))
    roots_str = ", ".join(str(r) for r in roots) or "None"

    step_defs = []
    step_refs = []
    for idx, st in enumerate(steps):
        sname = f"st{idx + 1}"
        step_refs.append(sname)
        step_defs.append(f"{sname} = StepsItem({json.dumps(st['title'])}, {json.dumps(st['details'])})")

    return f"""
root = Card([hdr, kpis, div1, chart, div2, steps_blk, actions])
hdr = CardHeader("Symbolic & Numeric Math Solver", {json.dumps(expr)})
kpis = Grid([Metric("Real Roots", {json.dumps(roots_str)}, "Exact", "up"), Metric("Samples", {len(plot.get('values', []))}, "Braille Plot", "neutral")], 2)
div1 = Divider("Function Plot f(x)")
chart = LineChart({labels}, [Series("f(x)", {values})])
div2 = Divider("Step-by-Step Derivation")
steps_blk = Steps([{', '.join(step_refs)}])
{chr(10).join(step_defs)}
actions = Buttons([Button("Plot x^3 - 3x = 0", @ToAssistant("math:x^3 - 3x = 0"), "primary"), Button("Copy Roots", @CopyToClipboard({json.dumps(roots_str)}), "secondary")], "row")
"""


async def stream_text_chunks(
    text: str,
    on_delta: Callable[[str], None],
    on_done: Callable[[], None],
    chunk_size: int = 42,
    interval: float = 0.012,
) -> None:
    try:
        for i in range(0, len(text), chunk_size):
            on_delta(text[i : i + chunk_size])
            await asyncio.sleep(interval)
        on_done()
    except asyncio.CancelledError:
        return
