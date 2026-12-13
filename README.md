<div align="center">

<a href="https://www.openui.com" target="_blank" rel="noopener noreferrer">
  <img src="./assets/viframe-banner.svg" alt="viframe" width="100%" />
</a>

### **Split-Pane Vim-Style Terminal OS & Native Python Renderer for OpenUI Lang 1.0**

Built for **Burn The Chat (OpenUI Buildathon)** — **Renderer Track**

[![OpenUI Lang 1.0](https://img.shields.io/badge/OpenUI%20Lang-1.0%20Conformant-60a5fa?style=flat-square)](https://www.openui.com)
[![Spec Fixtures](https://img.shields.io/badge/Spec%20Fixtures-59%2F59%20Passing-4ade80?style=flat-square)](#verification)
[![Test Suite](https://img.shields.io/badge/Tests-59%2F59%20Passing-4ade80?style=flat-square)](#verification)
[![License: MIT](https://img.shields.io/badge/License-MIT-e4e4ea?style=flat-square)](./LICENSE)

<br />

<img src="./assets/demo.gif" alt="viframe live streaming terminal dashboard demo" width="92%" />

</div>

---

## Why `viframe`?

Chat interfaces lock AI answers inside scrolling walls of text. **`viframe`** is a **native Python terminal renderer with Vim-style modes** (no browser, no React/Node runtime, and not a Lua/Neovim plugin) that splits your terminal into two synchronized panes:

- **Left Pane (`VIframe - openui studio · CHAT & TRACE`)**: Conversational prompt input (`INSERT` mode), animated stage status (`thinking...` → `scraping <source>...` → `rendering...`), collapsible tool traces (`t` to toggle), and expandable source/JSON inspection (`e`).
- **Right Pane (`OPENUI RENDER`)**: Idle welcome screen (`welcome to viframe by openui`) with a live `:components` gallery dogfooding every component, plus real-time streamed **OpenUI Lang 1.0** UIs — nested `Table`s (table-in-table and list-in-table), `List`/`ListBlock`, `TodoList`, `Quote`, syntax-highlighted `CodeBlock`, box-drawing `Flow` diagrams, `CandlestickChart`, Braille `LineChart`/`AreaChart`/`ScatterChart`, `BarChart`/`HorizontalBarChart`/`PieChart`, `Form` controls, `Modal`s, `Callout`s, `ImageCard`s, and native **Kitty / Sixel / TrueColor Half-Block** images.

<div align="center">
  <img src="./assets/preview1.png" alt="viframe Service Control Center" width="48%" />
  <img src="./assets/preview2.png" alt="viframe Live Gateway System Telemetry" width="48%" />
</div>

---

## Key Features

- **59/59 OpenUI Lang 1.0 Spec Conformance**: Passes all `spec/fixtures/1.0/` cases (`grammar`, `entry`, `streaming`, `evaluation`, `state`, `actions`, `editing`, `errors`).
- **Multi-Turn Refinement (`editMode`)**: Follow-up messages like `"only top 5"` or `"make it a bar chart"` patch the active view in place via `merge_statements` instead of re-rendering from scratch, with `Backspace`/`u` undo stack support.
- **Auto-Discovered Plugin `skills/` System** (`openui_vi/skills/`):
  - `system`: Live host `/proc` CPU, memory, load average, and top process `Table` + `HorizontalBarChart` + `Flow` pipeline.
  - `anime`: Live AniList GraphQL / Jikan (MAL) latest & popular anime with `Table` (nested genre lists) + `ImageCard` poster grid + `BarChart`.
  - `movies`: Trending & searched movies/TV shows via TVMaze API with `Table` + `ImageCard` poster grid + ratings chart.
  - `crypto`: CoinGecko live prices, 24h changes, 7d sparklines, and BTC OHLC `CandlestickChart`.
  - `github`: Trending & searched GitHub repositories with stars, forks, and language tags.
  - `web`: `:open <url>` or pasted URLs rendered into clean readable summaries + extracted `ImageGallery`.
  - Backed by an in-memory **TTL cache** (`ttl_cache.py`), timeouts, retries, and natural-language routing.
- **Native Rich Rendering**:
  - **Images**: Auto-detects **Kitty Graphics Protocol** → **Sixel** → **24-bit TrueColor Half-Block (`▀`)** with Pillow decoding and disk cache (`/tmp/openui-vi-cache`).
  - **Opaque `#0d1017` / `#141822` Palette**: Synchronized-output (`\x1b[?2026h`) line-diffed compositor with graceful `80x24` degradation.
- **Vim-Style Modes & Commands**:
  - `NORMAL`, `INSERT` (`i`/`a`), `COMMAND` (`:`), `SEARCH` (`/`), plus a `?` / `:help` **Which-Key** overlay and `:components` gallery jump.

---

## Quickstart

### One-Line Install (`curl | sh`)

```bash
curl -fsSL https://raw.githubusercontent.com/Nirikshak01/openui-vi/main/scripts/install.sh | sh
viframe
```

First run guides you through **Profile Name**, **API Key**, **Base URL**, **Model**, **Theme** (`tokyo-night`, `midnight`, `catppuccin`, `gruvbox`, `nord`), and **Border Style** (`rounded` / `sharp`). You can also configure anytime via `viframe --setup` or `export` variables:

```bash
export OPENUI_API_KEY="..."        # or THESYS_API_KEY / OPENAI_API_KEY
export OPENUI_BASE_URL="https://api.thesys.dev/v1"
export OPENUI_MODEL="google/gemini-3.6-flash-free"
```

### From Source

```bash
git clone https://github.com/Nirikshak01/openui-vi.git
cd openui-vi
pip install -e .

# Launch interactive split-pane Chat + OpenUI Render
viframe

# Or run directly without installing
./bin/viframe --demo          # Service & System Control Center
./bin/viframe --demo anime    # Anime Poster Grid + Drill-Down
./bin/viframe --demo math     # Symbolic/Numeric Math Solver + Braille Plot

# Live Skills & OpenUI Gateway
viframe "latest anime this month"
viframe "show live system metrics and top processes"
viframe "bitcoin price and candlestick chart"
viframe "show trending github repos"
viframe "https://example.com"
```

---

## Vim Keybindings & Commands

| Key / Command | Action |
| --- | --- |
| `<Tab>` | Switch active pane (`CHAT` ↔ `UI`) |
| `i` / `a` | Enter `INSERT` mode to type in chat (`<CR>` sends, `<Esc>` exits) |
| `j` / `k`, `gg` / `G`, `<C-d>` / `<C-u>` | Smooth-scroll active pane |
| `w` / `b` / `J` / `K` | Move widget focus in `UI` pane |
| `<CR>` / `<Space>` | Activate widget, drill down, or toggle `TodoList` / `Checkbox` |
| `e` | Expand/collapse OpenUI Lang source & tool JSON inspector |
| `t` | Collapse/expand thinking & scraping trace steps in chat |
| `/` | Enter `SEARCH` mode (`<Esc>` clears) |
| `:` | Enter `COMMAND` mode (`:components`, `:skills`, `:theme`, `:open <url>`, `:export`, `:demo`, `:help`, `:q`) |
| `?` | Toggle Which-Key help overlay |
| `<Backspace>` / `u` | Pop navigation / refinement history stack |
| `r` | Toggle raw OpenUI Lang view |

---

## Writing a New Skill

Drop any `.py` file inside `openui_vi/skills/` implementing `Skill`:

```python
from openui_vi.skills.base import Skill

class MySkill(Skill):
    name = "weather"
    description = "Live city weather"
    triggers = ("weather", "forecast", "temperature")

    async def fetch(self, query: str, trace=None) -> dict:
        if trace:
            trace("Fetching forecast...")
        return {"city": "Tokyo", "temp": "18C"}

    def render(self, data: dict) -> str:
        return f'root = Card([CardHeader("Weather", "{data["city"]}"), Metric("Temp", "{data["temp"]}")])'
```

It is auto-discovered at startup and immediately available to natural-language routing and `:skills`.

---

## 1-Minute Demo Script

1. **0:00–0:15 — Launch & Component Gallery**: Run `./bin/viframe --demo` (or `viframe` for live mode), then type `:components` to showcase nested `Table`s, `Flow` diagrams, `CandlestickChart`, `BarChart`, `Form` controls, and `ImageCard`s.
2. **0:15–0:30 — Live Skill + Zero-LLM Drill-Down**: Press `i`, type `latest anime`, press `<CR>`. Focus an anime card in the right pane and press `<CR>` on **Open Details** to open the full poster + synopsis detail view locally without an LLM call.
3. **0:30–0:45 — Command Palette & Live Themes**: Press `Ctrl+P` (or `Alt+Space`) to open the Command Palette, select **Setup & Theme Studio** (`:setup`) or **Cycle Color Theme** (`:theme`) to switch live between `tokyo-night`, `catppuccin`, `dracula`, `gruvbox`, `nord`, `kanagawa`, and `rose-pine` with `rounded`/`sharp` borders.
4. **0:45–1:00 — Multi-Turn & Inspection**: Press `t` to expand/collapse chat traces, `e` to inspect the live OpenUI Lang 1.0 source + JSON payload, and `Backspace` to pop the navigation stack.

---

## Known Limits

- **2D Matrix Charts**: `HeatmapChart` and `CalendarHeatmap` are not yet implemented in terminal rendering.
- **Modifier-Only Keys**: Terminals/WMs intercept bare `Alt` press-release, so the Command Palette uses `Ctrl+P` (with `Alt+Space` when forwarded by the terminal).
- **Terminal Image Protocols**: High-res inline images require Kitty or Sixel support; other terminals automatically fall back to 24-bit TrueColor half-block (`▀`) rendering.
- **Offline / No-Key Mode**: Without an API key (or if disk/network is unavailable), deterministic skills and `--demo` continue working locally, while free-form AI prompts require a valid key in `--setup` or `export`.

---

## Verification

```bash
python3 demo_split.py
python3 -m unittest discover -s tests -t . -v
```
*(59/59 unit & integration tests passing; 59/59 official OpenUI Lang 1.0 spec fixtures passing when `../openui-ref` is present.)*

---

## Experimental: Neovim Lua Frontend (`nvim/viframe.nvim`)

> **Experimental:** `viframe` is primarily a standalone Python terminal OS. An optional thin Neovim (>= 0.10) Lua frontend lives in `nvim/viframe.nvim/` — it spawns `viframe --json-lines` via `vim.system()`, reads JSON-line render frames, and displays them in a floating window with extmarks (`:Viframe [prompt]`).

