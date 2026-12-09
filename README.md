<div align="center">

<a href="https://www.openui.com" target="_blank" rel="noopener noreferrer">
  <img src="./assets/viframe-banner.svg" alt="viframe" width="100%" />
</a>

### **Split-Pane Vim Terminal OS & Native Renderer for OpenUI Lang 1.0**

Built for **Burn The Chat (OpenUI Buildathon)** — **Renderer Track (Firestarter)**

[![OpenUI Lang 1.0](https://img.shields.io/badge/OpenUI%20Lang-1.0%20Conformant-60a5fa?style=flat-square)](https://www.openui.com)
[![Spec Fixtures](https://img.shields.io/badge/Spec%20Fixtures-59%2F59%20Passing-4ade80?style=flat-square)](#verification)
[![Test Suite](https://img.shields.io/badge/Tests-21%2F21%20Passing-4ade80?style=flat-square)](#verification)
[![License: MIT](https://img.shields.io/badge/License-MIT-e4e4ea?style=flat-square)](./LICENSE)

<br />

<img src="./assets/demo.gif" alt="viframe live streaming terminal dashboard demo" width="92%" />

</div>

---

## Why `viframe`?

Chat interfaces lock AI answers inside walls of scrolling text. **`viframe`** splits your terminal into two synchronized panes — **no browser, no Neovim, no React/Node runtime**:

- **Left Pane (`CHAT & TRACE`)**: Conversational prompt input (`INSERT` mode), live collapsible `"Searching… Fetching… Parsing… Rendering…"` tool traces (`t` to toggle), and expandable source/JSON inspection (`e`).
- **Right Pane (`OPENUI RENDER`)**: Real-time streamed **OpenUI Lang 1.0** components — box-drawing `Flow` diagrams, `CandlestickChart`, Braille `LineChart`/`AreaChart`, `Table`, interactive `TodoList` (`<Space>`), `Form` validation, `Modal`s, and native **Kitty / Sixel / TrueColor Half-Block** images.

<div align="center">
  <img src="./assets/preview1.png" alt="viframe Service Control Center" width="48%" />
  <img src="./assets/preview2.png" alt="viframe Live Gateway System Telemetry" width="48%" />
</div>

---

## Key Features

- **59/59 OpenUI Lang 1.0 Spec Conformance**: Passes all official `spec/fixtures/1.0/` cases (`grammar`, `entry`, `streaming`, `evaluation`, `state`, `actions`, `editing`, `errors`).
- **Auto-Discovered Plugin `skills/` System** (`openui_vi/skills/`):
  - `system`: Live host `/proc` CPU, memory, load average, and top process `Table` + `HorizontalBarChart` + `Flow` pipeline.
  - `anime`: Live AniList GraphQL / Jikan (MAL) popular & airing anime with poster grids, scores, genres, and synopsis.
  - `movies`: Trending & searched movies/TV shows via TVMaze API with posters and ratings.
  - `crypto`: CoinGecko live prices, 24h changes, 7d sparklines, and BTC OHLC `CandlestickChart`.
  - `github`: Trending & searched GitHub repositories with stars, forks, and language tags.
  - `web`: `:open <url>` or pasted URLs rendered into clean readable summaries + extracted `ImageGallery`.
  - Backed by an in-memory **TTL cache** (`ttl_cache.py`), retries, timeouts, and natural-language routing.
- **Native Rich Rendering**:
  - **Images**: Auto-detects **Kitty Graphics Protocol** -> **Sixel** -> **24-bit TrueColor Half-Block (`▀`)** with thread-pool Pillow decoding and disk cache (`/tmp/openui-vi-cache`).
  - **Diagrams & Charts**: Box-drawing `Flow` / `Diagram`, OHLC `CandlestickChart`, 2x4 Braille `LineChart` / `AreaChart` / `ScatterChart`, `BarChart`, `HorizontalBarChart`, `PieChart`, and interactive `TodoList`.
- **Full Vim Modes & Commands**:
  - `NORMAL`, `INSERT` (`i`/`a`), `COMMAND` (`:`), `SEARCH` (`/`), plus a `?` **Which-Key** help overlay.

---

## Quickstart

```bash
git clone https://github.com/Nirikshak01/openui-vi.git
cd openui-vi
pip install -r requirements.txt
chmod +x bin/viframe bin/openui-vi

# Launch interactive split-pane Chat + OpenUI Render (starts in INSERT mode)
./bin/viframe

# Offline streaming demos (no API key needed)
./bin/viframe --demo          # Service & System Control Center
./bin/viframe --demo anime    # Anime Poster Grid + Drill-Down
./bin/viframe --demo math     # Symbolic/Numeric Math Solver + Braille Plot

# Live Skills & OpenUI Gateway
./bin/viframe "give me latest popular anime"
./bin/viframe "show live system metrics and top processes"
./bin/viframe "bitcoin price and candlestick chart"
./bin/viframe "show trending github repos"
./bin/viframe "https://example.com"
```

---

## Vim Keybindings & Commands

| Key / Command | Action |
| --- | --- |
| `<Tab>` | Switch active pane (`CHAT` <-> `UI`) |
| `i` / `a` | Enter `INSERT` mode to type in chat (`<CR>` sends, `<Esc>` exits) |
| `j` / `k` / `h` / `l`, `gg` / `G`, `<C-d>` / `<C-u>` | Navigate widgets or scroll active pane |
| `<CR>` / `<Space>` | Activate widget, drill down, or toggle `TodoList` / `Checkbox` |
| `e` | Expand/collapse OpenUI Lang source & tool JSON inspector |
| `t` | Collapse/expand thinking & scraping trace steps in chat |
| `/` | Enter `SEARCH` mode (`<Esc>` clears) |
| `:` | Enter `COMMAND` mode (`:skills`, `:theme`, `:open <url>`, `:export`, `:demo`, `:help`, `:q`) |
| `?` | Toggle Which-Key help overlay |
| `<Backspace>` / `u` | Pop navigation stack |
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

## Verification

```bash
python3 demo_split.py
python3 -m unittest discover -s tests -t . -v
```
