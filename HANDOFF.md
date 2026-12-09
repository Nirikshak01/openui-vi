# HANDOFF.md — `viframe` (`openui-vi`)

## Status by Phase

### Phase 1 — Welcome & Component Gallery (`1764f89`)
- **Done:**
  - Implemented `Hero`, `Quote`/`Blockquote`, `ImageCard` (poster + title + subtitle + badge + drill-down action), and multi-line cell support in `_render_table` (table-inside-table, list-inside-table, automatic re-rendering when columns scale down) in `openui_vi/tui/components.py`.
  - Fixed `List`/`ListBlock` numbering and wrapping for plain string items in `openui_vi/tui/components.py`.
  - Created `openui_vi/tui/welcome.py` with `read_pyproject_version()` (reads `pyproject.toml` via `tomllib`), `register_welcome_images()`, `GALLERY_SECTIONS`, and `build_welcome_program()` dogfooding every component in OpenUI Lang 1.0 (`Hero("welcome to viframe by openui", ...)`, nested `Table`, `List`/`ListBlock`, `TodoList`, `Quote`, `CodeBlock`, `Flow`, `LineChart`, `AreaChart`, `ScatterChart`, `BarChart`, `HorizontalBarChart`, `PieChart`, `CandlestickChart`, `Form` with all controls, `Modal` trigger, `Callout`/`TagBlock`, `Metric`/`Progress`, `ImageCard` for `"naruto / anime details"` and `"fight club / movies details"`).
  - Updated `openui_vi/tui/app.py`: left pane header `"VIframe - openui studio · CHAT & TRACE"`, input placeholder `"type what you want"`, `:components` command to jump to `"available components"`, and smooth `j`/`k` scrolling in the right pane (`w`/`b`/`J`/`K` for widget focus).
  - Added `tests/test_welcome_gallery.py`.

### Phase 2 — Chat Pane & Thinking Animation (`6585b5f`)
- **Done:**
  - Added `ChatEntry.stage` and `_stage_from_message()` in `openui_vi/tui/app.py`, driven by real stage events (`thinking`, `scraping <source>`, `rendering`) from `openui_vi/gateway.py` and skills.
  - Updated `OpenUIViApp.run()` loop to advance `spinner_idx` at ~10 fps (`>= 0.10s`) using the synchronized-output diff renderer (`\x1b[?2026h`).
  - Streamed assistant summary text progressively in the left pane in lockstep with right-pane OpenUI Lang streaming.
  - Kept collapsible tool trace (`t` key).
  - Rendered `self.error_message` as an OpenUI `Callout("error", ...)` inside a `Card` in the right pane (no raw Python tracebacks).
  - Added `tests/test_chat_animation.py`.

### Phase 3 — Data Skills End to End (`2ae3f32`)
- **Done:**
  - Updated `openui_vi/skills/anime.py`: cleaned query filler words (`"latest anime this month"`), rendered both `Table` (with nested `List` of genres) and `Grid` of `ImageCard`s with posters plus `BarChart`, and added `summarize()`.
  - Updated `openui_vi/skills/movies.py`: rendered `Table` + `Grid` of `ImageCard`s with posters + `HorizontalBarChart` + `summarize()`.
  - Updated `openui_vi/skills/system.py`: added `GLOBAL_CACHE` (`TTLCache`, 5s TTL) and `Callout("error", ...)` fallback.
  - Verified `crypto`, `github`, `web` skills all have timeouts, `TTLCache`, and `Callout("error", ...)` fallbacks.
  - Added `tests/test_skills_fixtures.py` with recorded-fixture tests (no live network) for all 6 skills + offline/timeout error paths.

### Phase 4 — Multi-Turn Refinement (`d0ca4d9`)
- **Done:**
  - Created `openui_vi/tui/refinement.py` (`is_refinement_prompt`, `build_local_refinement_patch`) supporting deterministic `merge_statements` patches for `"only top N"` / `"top N"` and `"make it a <bar|line|area|pie|horizontal bar> chart"` / `"table"`, plus Gateway `editMode=True` + `merge_statements` fallback for arbitrary edits.
  - Wired `INSERT` mode `<CR>` and `launch_prompt(..., edit_mode=True, push_stack=True)` in `openui_vi/tui/app.py` so refinements push onto `self.stack` before patching, keeping `Backspace` / `u` undo working.
  - Added `tests/test_refinement.py`.

### Phase 5 — Ship-Ready (`652ab7f`)
- **Done:**
  - Rewrote `README.md` to accurately describe `viframe` as a native Python terminal renderer with Vim-style modes (not a Lua/Neovim plugin), updated keybindings and test badges.
  - Verified `pip install -e .` in a clean venv produces a working `viframe --help` CLI entrypoint.
  - Added `.github/workflows/test.yml` and CI-only guard in `tests/test_conformance.py` when `CI=true` and `../openui-ref` is not present.
  - Updated `?` / `:help` overlay in `openui_vi/tui/app.py` with `:components`, `j/k` scroll, `w/b` focus, `u/Bksp` undo, `t` trace.
  - Added `assets/RECORDING.md` (no terminal recorder `vhs`/`asciinema`/`agg`/`ttygif` was installed in the environment).

### Phase 6 — Stretch (`viframe.nvim`)
- **Done:**
  - Added `openui_vi/nvim_bridge.py` (`--json-lines` stdio mode in `openui_vi/cli.py`).
  - Added thin experimental Neovim Lua plugin in `nvim/viframe.nvim/lua/viframe/init.lua` and `nvim/viframe.nvim/plugin/viframe.lua` (`:Viframe [prompt]`), clearly labelled **experimental** in `README.md`.
  - Added `tests/test_nvim_bridge.py`.

## Not Done / Known Limitations
- **Terminal recording (`assets/demo.gif`, `assets/preview*.png`)**: Not re-recorded because `vhs`, `asciinema`, `agg`, and `ttygif` are not installed in this environment. Exact instructions are in `assets/RECORDING.md`.
- **Live network / LLM Gateway**: Not tested against live `THESYS_API_KEY` or live external APIs in the automated suite (all skill tests use recorded fixtures).
- **Multi-turn refinement**: Deterministic local patches handle `"only top N"` / `"limit N"` and `"make it a <chart|table>"` offline; arbitrary natural-language refinements require `THESYS_API_KEY` for Gateway `editMode=True`.

## Verification Commands
```bash
cd ~/openui-hackathon/openui-vi
python3 -m unittest discover -s tests -t . -v
python3 demo_split.py
./bin/viframe --help
```
All 35 unit tests (including 59/59 OpenUI Lang 1.0 conformance fixtures) and `demo_split.py` pass as of the final commit.

## Things to Double-Check During Audit
1. Interactive TTY behavior of `./bin/viframe` and `./bin/viframe --demo` in a real 80x24 and 132x40 terminal (Kitty/Sixel/Half-block image placement after scrolling `:components`).
2. `nvim/viframe.nvim` in a live Neovim >= 0.10 session (`:Viframe`).
3. Live `THESYS_API_KEY` Gateway streaming + `editMode` multi-turn patching.
