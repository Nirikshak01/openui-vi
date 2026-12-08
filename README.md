<div align="center">

<a href="https://www.openui.com" target="_blank" rel="noopener noreferrer">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/openui-logo-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="./assets/openui-logo-light.svg" />
    <img src="./assets/openui-logo-light.svg" alt="OpenUI" width="240" />
  </picture>
</a>

# openui-vi

**Zero-Browser, Vim-Native Terminal OS & Native Renderer for OpenUI Lang 1.0**

Built for **Burn The Chat (OpenUI Buildathon)** — **Renderer Track (Firestarter)**

[![OpenUI Lang 1.0](https://img.shields.io/badge/OpenUI%20Lang-1.0%20Conformant-60a5fa?style=flat-square)](https://www.openui.com)
[![Spec Fixtures](https://img.shields.io/badge/Spec%20Fixtures-59%2F59%20Passing-4ade80?style=flat-square)](#verification)
[![Zero Dependencies](https://img.shields.io/badge/Runtime-Python%203.11%2B%20%2B%20curl-a78bfa?style=flat-square)](#requirements)
[![License: MIT](https://img.shields.io/badge/License-MIT-e4e4ea?style=flat-square)](./LICENSE)

<br />

<img src="./assets/demo.gif" alt="openui-vi live streaming terminal dashboard demo" width="92%" />

</div>

---

## Why `openui-vi`?

Chat interfaces lock AI responses inside walls of scrolling markdown. **`openui-vi`** burns the chat directly inside your terminal: run one command, execute real local tools (system telemetry, web/media scraping, symbolic math), stream **OpenUI Lang 1.0** incrementally from **OpenUI Gateway**, and interact with a centered, flicker-free **Vim-native TUI** complete with Braille charts, box-drawn tables, forms, modals, and **native terminal images** (Kitty / Sixel / 24-bit TrueColor Half-Block).

<div align="center">
  <img src="./assets/preview1.png" alt="openui-vi Service Control Center" width="48%" />
  <img src="./assets/preview2.png" alt="openui-vi Live Gateway System Telemetry" width="48%" />
</div>
<br />
<div align="center">
  <img src="./assets/preview.png" alt="openui-vi Live Braille LineChart Telemetry" width="88%" />
</div>

---

## Key Features

- **59/59 OpenUI Lang 1.0 Spec Conformance**: Passes all official `spec/fixtures/1.0/` cases (`grammar`, `entry`, `streaming`, `evaluation`, `state`, `actions`, `editing`, `errors`).
  - Incremental streaming parser with `auto_close` and Section 4 statement completion locks.
  - Full built-in evaluator (`@Count`, `@Sum`, `@Avg`, `@Min`, `@Max`, `@First`, `@Last`, `@Filter`, `@Sort`, `@Round`, `@Abs`, `@Floor`, `@Ceil`, `@Each`), reactive `$var` bindings, `Query`/`Mutation`, Section 7 `editMode` statement merging (`merge_statements`), and Section 8 drop-and-render error recovery.
- **Full OpenUI Component Library Coverage**:
  - **Layout**: `Stack`, `Card`, `Grid`, `Tabs`/`TabItem`, `Accordion`/`AccordionItem`, `SectionBlock`/`SectionItem`, `Steps`/`StepsItem`, `Carousel`, `Modal`, `Divider`/`Separator`
  - **Content & Media**: `CardHeader`, `InlineHeader`, `TextContent`/`Text`, `BoldText`, `MarkDownRenderer`, `CodeBlock` (single-pass ANSI syntax highlighting), `Callout`/`TextCallout`, `Image`, `ImageBlock`, `ImageGallery`, `Sources`
  - **Card Blocks & Data**: `VisualCardBlock`, `CompositeCardBlock`, `OverviewCardBlock`, `ContextCardBlock`, `SnippetCardBlock`, `Table`/`Col`, `EditableTable`, `EntityList`, `ListBlock`/`ListItem`, `FollowUpBlock`, `Metric`/`Stat`, `Progress`, `Tag`/`Badge`
  - **Charts**: `LineChart`, `AreaChart`, `BarChart`, `HorizontalBarChart`, `PieChart`, `RadialChart`, `SingleStackedBarChart`, `ScatterChart`, `RadarChart` (rendered via 2x4 Unicode Braille `⣿` and eighth-block `█▇▆▅▄▃▂▁` canvases)
  - **Interactive Forms**: `Form`, `FormControl`, `Input`, `TextArea`, `Select`, `Checkbox`, `Toggle`, `RadioGroup`, `CheckBoxGroup`, `SwitchGroup`, `Chips`, `OptionCards`, `Slider`, `DatePicker`, `Button`/`Buttons`/`IconButton` with all 9 OpenUI validation rules
- **Aspect-Preserving Native Image Pipeline (`/tmp/openui-vi-cache`)**:
  - Auto-detects **Kitty Graphics Protocol** (Kitty / Ghostty / WezTerm), **Sixel**, or **24-bit TrueColor Half-Block (`▀`)**.
  - Aspect-ratio-safe canvas containment (`ImageOps.contain`), synchronized `\x1b[?2026h` redraws, scroll cleanup (`\x1b_Ga=d,d=A\x1b\\`), and automatic occlusion hiding under active `Modal` / `Select` overlays.
- **Live Tool-Calling Loop (`curl -N` SSE)**:
  - `get_system_metrics`: Live CPU load, RAM, disk, and top `/proc` processes.
  - `fetch_top_anime` / `get_anime_details` / `fetch_webpage`: Live remote data & verified image URLs.
  - `solve_and_plot`: Symbolic/numeric equation solver with step-by-step derivations and chart coordinates.
- **Vim Navigation Stack & Burn-The-Chat `/` Bar**:
  - Drill down into details (`<CR>`), pop back (`<Backspace>` / `u`), or refine the live UI in-place (`/` with `editMode` patching).

---

## Requirements

- **Python 3.11+** (`Pillow` for image encoding/resizing)
- **`curl`** on `PATH` (used for zero-dependency SSE streaming and async image/web fetching)

---

## Quickstart

```bash
git clone https://github.com/Nirikshak01/openui-vi.git
cd openui-vi
chmod +x bin/openui-vi

# 1. Offline streaming demos (no API key required)
./bin/openui-vi --demo          # Flagship Service & System Control Center
./bin/openui-vi --demo ops      # Explicit Ops & Telemetry Control Center
./bin/openui-vi --demo math     # Symbolic/Numeric Math Solver + Braille Plot
./bin/openui-vi --demo anime    # Poster Cards + Drill-Down Explorer

# 2. Live OpenUI Gateway + real tool execution
npx @openuidev/cli@latest generate-api-key
export THESYS_API_KEY="sk-th-..."

./bin/openui-vi "show live system metrics and top processes control center"
./bin/openui-vi "solve x^3 - 6x^2 + 11x - 6 = 0 step by step with plot"
./bin/openui-vi "find top latest popular anime for me"
```

---

## Vim Keybindings

| Key | Action |
| --- | --- |
| `j` / `k` / `h` / `l`, `<Tab>` / `<S-Tab>` | Navigate focusable widgets (`Tabs`, `Inputs`, `Buttons`, `Cards`, `Sliders`) |
| `gg` / `G` / `<C-d>` / `<C-u>` | Jump top/bottom or half-page scroll |
| `<CR>` / `<Space>` | Activate button, toggle checkbox/accordion, edit input, open select picker, or drill down |
| `<Backspace>` / `u` | Pop navigation stack (return to previous view) |
| `/` | Inline single-line refinement bar (`editMode` statement patching) |
| `r` | Toggle Raw OpenUI Lang Inspector |
| `q` / `<Esc>` | Close active overlay or exit cleanly |

---

## Architecture

```text
openui-vi/
├── bin/openui-vi              # Standalone CLI launcher
├── openui_vi/
│   ├── cli.py                 # CLI options (--demo, --model, --image-protocol)
│   ├── config.py              # AppConfig + secure THESYS_API_KEY resolution
│   ├── prompt.py              # OpenUI Lang 1.0 system prompt + editMode instructions
│   ├── gateway.py             # Async curl -N SSE client + multi-round tool loop
│   ├── demo.py                # Offline streaming demos (ops, math, anime)
│   ├── lang/                  # Pure Python OpenUI Lang 1.0 core
│   │   ├── lexer.py           # Protocol markers, fences, comments, auto_close, tokenizer
│   │   ├── parser.py          # Incremental StreamingParser + LibrarySchema validation
│   │   ├── evaluator.py       # Expressions, 14 built-ins, $state, actions, serializer
│   │   ├── merge.py           # Sec 7 editMode merge_statements + orphan GC
│   │   └── validator.py       # Sec 5.4 form input validation rules
│   ├── tui/                   # Synchronized ANSI compositor & component renderer
│   │   ├── terminal.py        # Raw termios, SIGWINCH, \x1b[?2026h diffed flush
│   │   ├── image.py           # Async disk-cached Kitty / Sixel / Half-block pipeline
│   │   ├── charts.py          # Unicode Braille & Block chart renderers
│   │   ├── markdown.py        # Rich markdown, Unicode math, single-pass code highlight
│   │   ├── components.py      # Full OpenUI Library + Chat Library components
│   │   └── app.py             # Centered floating UI, navigation stack, / bar, overlays
│   └── tools/                 # Live execution & scraping tools
│       ├── router.py          # OpenAI tool declarations + async dispatcher
│       ├── system.py          # Live /proc CPU/RAM/disk/process metrics + clipboard
│       ├── math_engine.py     # Safe AST & polynomial solver + plot coordinates
│       └── scraper.py         # Jikan/AniList & HTML scraper via async curl
└── tests/
    ├── test_conformance.py    # 59/59 official OpenUI 1.0 spec fixture runner
    ├── test_components.py     # Component & code highlight snapshot tests
    ├── test_image.py          # Kitty / Sixel / Half-block & local file tests
    ├── test_tools.py          # Math solver, system metrics, prompt & tool router tests
    └── test_app_e2e.py        # End-to-end centered panel, drill-down & modal occlusion
```

---

## Verification

```bash
python3 -m unittest discover -s tests -v
```
