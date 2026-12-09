# SUBMISSION.md — `viframe` (`openui-vi`)

**Track:** Burn The Chat (OpenUI Buildathon) — Renderer Track

---

## 150-Word Pitch

AI chat traps rich answers—tables, charts, workflows, and media—inside scrolling walls of markdown text. **`viframe`** burns the chat box by splitting your terminal into two synchronized panes in pure Python with Vim-native ergonomics: a `CHAT & TRACE` pane on the left and a live, interactive `OPENUI RENDER` pane on the right.

Powered by a full **OpenUI Lang 1.0** parser, evaluator, and streaming runtime passing **59/59** official spec conformance fixtures, `viframe` streams structured UIs progressively at ~10 fps without a browser, React, or Node runtime. It renders nested tables (tables and lists inside table cells), Braille `LineChart`/`AreaChart`/`ScatterChart`, OHLC `CandlestickChart`, box-drawing `Flow` diagrams, interactive `TodoList`/`Form`/`Modal`s, and native **Kitty / Sixel / TrueColor Half-Block** `ImageCard`s—plus multi-turn `editMode` refinements (`"only top 5"`, `"make it a bar chart"`) with instant `u`/`Backspace` undo.

---

## Feature List

- **Spec Coverage (59/59 Fixtures + Fuzzing):**
  - Full OpenUI Lang 1.0 lexer, parser, streaming parser, evaluator, `$var` state store, built-ins (`@Count`, `@Avg`, `@Max`, `@Filter`, `@Sort`, `@Each`, etc.), actions (`@Set`, `@Reset`, `@OpenUrl`, `@ToAssistant`, `@DrillDown`), and `merge_statements` (`editMode`).
  - Random 1–7 char chunk-fuzzing across all 59 conformance fixtures matches batch parsing.
- **Streaming Quality & Terminal Robustness:**
  - Synchronized-output (`\x1b[?2026h`) line-diffed compositor on an opaque `#0d1017` / `#141822` palette with zero flicker.
  - Real-time stage animation (`thinking` → `scraping <source>` → `rendering`) at ~10 fps while assistant summary text streams in parallel.
  - SGR mouse wheel scrolling (`SCROLL_UP`/`SCROLL_DOWN`), multi-byte UTF-8 input, `SIGWINCH`/`SIGTERM`/`atexit` terminal restoration, and verified layouts at `80x24`, `120x40`, and `200x60`.
- **Code Quality & Security:**
  - Zero-dependency `curl` transport with `-K` `0600` auth config (no API key in `argv`), `http`/`https`-only scheme allowlist, redirect/filesize caps, `0700` image cache, `TTLCache` + timeouts on all 6 auto-discovered skills (`anime`, `movies`, `crypto`, `github`, `system`, `web`), and 41 unit/integration tests.

---

## Honest Limitations

- Live external API skills (`anime`, `movies`, `crypto`, `github`, `web`) and LLM Gateway streaming require network access (and `THESYS_API_KEY` for free-form LLM generation); offline deterministic refinements cover `"only top N"` and chart/table conversions.
- Static type-checking/linting (`ruff`, `mypy`) were not run in this environment as those tools were not installed.
- `assets/demo.gif` and `assets/preview*.png` were not re-recorded because no terminal recorder (`vhs`/`asciinema`) was installed; `assets/RECORDING.md` documents the exact commands.
- `nvim/viframe.nvim` is an experimental thin Lua frontend requiring Neovim ≥ 0.10.

---

## 60–90 Second Demo Script

```bash
# 0:00 - 0:15: Launch viframe and inspect the welcome + live component gallery
./bin/viframe
# Type :components <CR>, scroll with j/k or mouse wheel

# 0:15 - 0:40: Live data skill + stage animation + nested table & ImageCards
# Press i, type:
latest anime this month
# Watch: thinking -> scraping anilist/jikan -> rendering
# Press t to collapse/expand tool traces

# 0:40 - 0:60: Multi-turn editMode refinement + undo stack
# Press i, type:
only top 3
# Press i, type:
make it a bar chart
# Press u (or Backspace) to pop back through history

# 0:60 - 0:80: Offline demo + interactive modal/tabs
./bin/viframe --demo
# Press w/b to focus tabs/buttons, <CR> to open Modal, ? for Which-Key, :q to quit
```

---

## Social Posts

### X Post (254 chars)
> Built `viframe` for #BurnTheChat — a zero-browser, Vim-native split-pane terminal renderer for OpenUI Lang 1.0 in pure Python.
>
> 59/59 spec fixtures, Braille/Candlestick charts, Kitty/Sixel/Half-block posters, mouse scroll & multi-turn editMode.
>
> #OpenUI #TerminalUI

### LinkedIn Post
> Excited to share **`viframe` (`openui-vi`)** for the **@openuidev #BurnTheChat** Buildathon (Renderer Track)!
>
> Chat interfaces trap rich answers inside scrolling walls of text. `viframe` splits your terminal into two synchronized panes in pure Python—no browser, no React, no Node runtime:
> - **Left (`CHAT & TRACE`)**: Vim `INSERT`/`NORMAL`/`COMMAND` modes, live stage animation (`thinking` → `scraping` → `rendering`), and collapsible tool traces (`t`).
> - **Right (`OPENUI RENDER`)**: Progressive OpenUI Lang 1.0 rendering—nested tables, `Quote`, syntax-highlighted `CodeBlock`, box-drawing `Flow` diagrams, Braille & OHLC `CandlestickChart`s, interactive `Form`s/`Modal`s, and native Kitty/Sixel/TrueColor Half-Block `ImageCard`s.
> - **Multi-turn `editMode`**: Follow-ups like `"only top 3"` or `"make it a bar chart"` patch the active UI via `merge_statements` with `u`/`Backspace` undo.
> - **59/59** OpenUI Lang 1.0 conformance fixtures passing + 41 unit/fuzz/snapshot tests.
>
> #BurnTheChat #OpenUI #GenerativeUI #TerminalUI
