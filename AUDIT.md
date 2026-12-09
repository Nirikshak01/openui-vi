# AUDIT.md — Principal Engineer & Judge-Simulator Audit

Baseline at audit start:
- `python3 -m unittest discover -s tests -t . -v`: **35/35** tests passing (including **59/59** OpenUI Lang 1.0 conformance fixtures).
- `ruff` / `mypy` / `pyright`: not installed in this environment.

---

## Findings

### P0 — Critical (Breaks Demo, UX, or Safety)

1. **Mouse wheel scrolling escapes alternate screen (`terminal.py:42, 58-60, 148-167` & `app.py:1200-1240`)**
   - **Why it matters:** `TerminalScreen.enter()` never enables SGR mouse tracking (`\x1b[?1000h\x1b[?1006h`), and `read_key_nonblocking()` reads at most 16 bytes and maps unknown CSI sequences to `"ESC"`. Scrolling with a mouse wheel or trackpad leaks raw escape codes / scrolls the outer terminal scrollback instead of scrolling `viframe`.
   - **Fix:** Enable `\x1b[?1000h\x1b[?1006h` in `enter()`, disable `\x1b[?1006l\x1b[?1000l` in `exit()`, parse complete SGR mouse sequences (`\x1b[<64;x;yM` → `SCROLL_UP`, `\x1b[<65;x;yM` → `SCROLL_DOWN`) in `read_key_nonblocking()`, and scroll the active pane (3 lines per wheel tick) in `OpenUIViApp._handle_key()`.

2. **Single-byte UTF-8 read corrupts multi-byte characters (`terminal.py:127`)**
   - **Why it matters:** `os.read(self._fd, 1).decode("utf-8", errors="replace")` splits multi-byte UTF-8 sequences (accented characters, emoji, CJK) into `\ufffd` replacement characters in chat input.
   - **Fix:** Inspect the leading byte (`0xC0..0xF7`) and read the remaining 1–3 continuation bytes before decoding.

3. **Terminal not restored on `SIGTERM` or `atexit` (`terminal.py:36-66`)**
   - **Why it matters:** Only `SIGWINCH` is registered. Receiving `SIGTERM` or an unhandled crash leaves the user's terminal stuck in cbreak mode, alternate screen, hidden cursor, and mouse tracking.
   - **Fix:** Register `SIGTERM` handler and `atexit.register(self.exit)` in `TerminalScreen.enter()`.

### P1 — High Priority (Security, Streaming, Robustness, Spec)

4. **API key visible in process arguments via `curl -H "Authorization: Bearer ..."` (`gateway.py:93-94`)**
   - **Why it matters:** Passing the Bearer token in `argv` exposes `THESYS_API_KEY` in `/proc/<pid>/cmdline` and `ps aux`.
   - **Fix:** Write the `Authorization` header to a `0600` temporary `curl` config file (`-K <cfg_path>`) and unlink it in `finally`.

5. **URL fetching lacks redirect cap, protocol-redirect lock, and max-filesize limit (`tools/scraper.py:28-44`, `skills/ttl_cache.py:46-58`)**
   - **Why it matters:** `curl -fsSL` follows unlimited redirects (including to non-HTTP schemes) and has no download size cap, risking memory exhaustion or SSRF-via-redirect.
   - **Fix:** Add `--proto =http,https --proto-redir =http,https --max-redirs 5 --max-filesize 2097152` and validate `urllib.parse.urlparse(url).scheme in ("http", "https")`.

6. **Idle CPU wakeups & redundant Kitty image re-uploads (`app.py:1290-1305`, `terminal.py:89-96`)**
   - **Why it matters:** When idle, the event loop wakes ~33 times/sec (`timeout=0.03` + `sleep(0.015)`). Also `TerminalScreen.render_frame()` deletes and re-emits Kitty placements on every redraw even when placements have not moved.
   - **Fix:** Use `timeout=0.15` when not streaming (`select` still wakes immediately on keypress) and track `_prev_placements` to skip redundant Kitty delete/re-upload cycles when unchanged.

7. **Word-boundary false positives in `Skill.match_score()` (`skills/base.py`)**
   - **Why it matters:** Substring matching can match partial words (e.g. `"price"` in `"apricot"`).
   - **Fix:** Use word-boundary `\b...\b` matching for alphanumeric triggers while keeping URL/command prefixes (`http://`, `https://`, `:open `) exact.

8. **Predictable `/tmp/openui-vi-cache` directory permissions (`config.py:12`, `tui/image.py:203`)**
   - **Why it matters:** World-accessible `/tmp/openui-vi-cache` is vulnerable on shared hosts.
   - **Fix:** Create cache directory with `mode=0o700` (`os.chmod(..., 0o700)`).

9. **Missing spec fuzzing, streaming edge-case, and multi-size golden-frame tests**
   - **Why it matters:** Upstream fixtures test fixed chunking, not arbitrary 1–7 char random chunking; terminal layout at `80x24`, `120x40`, `200x60` needs regression snapshots.
   - **Fix:** Add random-chunk parser fuzz tests across all 59 fixtures, streaming/UTF-8/mouse tests, and golden-frame layout tests at `80x24`, `120x40`, `200x60`.

### P2 — Polish

10. **`cli.py` `prog="openui-vi"` instead of `viframe` (`cli.py:15`)**
    - **Fix:** Use `prog="viframe"` (or invoked basename).
11. **Static analysis tools (`ruff`, `mypy`, `pyright`) unavailable in environment**
    - **Note:** Cannot run automated type/lint pass here; verified via unit tests and manual inspection.

---

## Final Resolution Report

- **Before / After Test Counts:** **35** tests → **41** tests (all passing, including **59/59** OpenUI Lang 1.0 conformance fixtures + random 1–7 char chunk fuzzing of all 59 fixtures + golden-frame snapshots at `80x24`, `120x40`, `200x60`).
- **Fixed (P0/P1/P2):**
  - **P0 #1 (`cb2cb64`):** Enabled SGR mouse wheel tracking (`\x1b[?1000h\x1b[?1006h` / `\x1b[?1006l\x1b[?1000l`), byte-by-byte CSI escape parsing so back-to-back scroll events are never dropped, and `SCROLL_UP`/`SCROLL_DOWN` handling in both `INSERT` and `NORMAL` modes.
  - **P0 #2 (`cb2cb64`):** Multi-byte UTF-8 input decoding in `TerminalScreen.read_key_nonblocking()`.
  - **P0 #3 (`cb2cb64`):** Added `SIGTERM` handler and `atexit` cleanup to guarantee terminal restoration.
  - **P1 #4 (`cb2cb64`):** Moved `Authorization: Bearer` header into a `0600` temp `curl` config file (`-K`).
  - **P1 #5 (`cb2cb64`):** Enforced `http`/`https` scheme allowlist, `--proto =http,https --proto-redir =http,https --max-redirs 5 --max-filesize 2097152` in `scraper.py` and `ttl_cache.py`.
  - **P1 #6 (`cb2cb64`):** Reduced idle wakeup rate (`timeout=0.15` when idle) and added `_prev_placements` diffing for Kitty overlays.
  - **P1 #7 (verified):** Confirmed `Skill.match_score()` in `openui_vi/skills/base.py` already uses `\b...\b` word boundaries.
  - **P1 #8 (`cb2cb64`):** Set `0700` permissions on `ImageManager` cache directory.
  - **P1 #9 (`68c4aea`):** Added `tests/test_fuzz_and_spec.py` and `tests/test_terminal_and_snapshots.py`.
  - **P2 #10 (`cb2cb64`):** Updated `cli.py` `prog="viframe"`.
- **Deferred / Remaining Risks:**
  - `ruff` / `mypy` / `pyright` were not installed in the environment.
  - Live Kitty/Sixel terminal rendering and live `THESYS_API_KEY` Gateway streaming were not run in a physical GUI terminal during this automated audit.
