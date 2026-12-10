"""ANSI-aware Unicode display-width utilities and sleek dark-minimalist palette."""

from __future__ import annotations

import re
import sys
import unicodedata

from .themes import BORDER_SETS, TEXT_STYLES, THEMES, BorderSet, TextStyle

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b_G.*?\x1b\\|\x1bP.*?\x1b\\")

RESET = "\x1b[0m"
BOLD = "\x1b[1m"
DIM = "\x1b[2m"
ITALIC = "\x1b[3m"
UNDERLINE = "\x1b[4m"
REVERSE = "\x1b[7m"

# Default to Tokyo Night palette; dynamically switched via apply_theme()
CURRENT_THEME = "tokyo-night"
CURRENT_BORDER_STYLE = "rounded"
CURRENT_TEXT_STYLE = "crisp"

FG_TEXT = str(THEMES["tokyo-night"]["FG_TEXT"])
FG_MUTED = str(THEMES["tokyo-night"]["FG_MUTED"])
FG_SUBTITLE = str(THEMES["tokyo-night"]["FG_SUBTITLE"])
FG_HEADER = str(THEMES["tokyo-night"]["FG_HEADER"])
FG_ACCENT = str(THEMES["tokyo-night"]["FG_ACCENT"])
FG_CYAN = str(THEMES["tokyo-night"]["FG_CYAN"])
FG_GREEN = str(THEMES["tokyo-night"]["FG_GREEN"])
FG_YELLOW = str(THEMES["tokyo-night"]["FG_YELLOW"])
FG_RED = str(THEMES["tokyo-night"]["FG_RED"])
FG_ORANGE = str(THEMES["tokyo-night"]["FG_ORANGE"])
FG_BORDER = str(THEMES["tokyo-night"]["FG_BORDER"])
FG_CARD_BORDER = str(THEMES["tokyo-night"]["FG_CARD_BORDER"])

BG_OUTER = str(THEMES["tokyo-night"]["BG_OUTER"])
BG_DARK = str(THEMES["tokyo-night"]["BG_DARK"])
BG_SURFACE = str(THEMES["tokyo-night"]["BG_SURFACE"])
BG_PRIMARY = str(THEMES["tokyo-night"]["BG_PRIMARY"])
BG_FOCUS = str(THEMES["tokyo-night"]["BG_FOCUS"])
BG_DANGER = str(THEMES["tokyo-night"]["BG_DANGER"])
BG_SUCCESS = str(THEMES["tokyo-night"]["BG_SUCCESS"])
BG_WARN = str(THEMES["tokyo-night"]["BG_WARN"])
BG_INFO = str(THEMES["tokyo-night"]["BG_INFO"])
BG_NEUTRAL = str(THEMES["tokyo-night"]["BG_NEUTRAL"])

SERIES_COLORS: list[str] = list(THEMES["tokyo-night"]["SERIES_COLORS"])  # type: ignore[arg-type]


def get_border_set() -> BorderSet:
    return BORDER_SETS.get(CURRENT_BORDER_STYLE, BORDER_SETS["rounded"])


def get_text_style() -> TextStyle:
    return TEXT_STYLES.get(CURRENT_TEXT_STYLE, TEXT_STYLES["crisp"])


def apply_theme(
    theme_name: str | None = None,
    *,
    border_style: str | None = None,
    text_style: str | None = None,
) -> tuple[str, str, str]:
    """Update active theme and appearance tokens across all loaded TUI modules."""
    global CURRENT_THEME, CURRENT_BORDER_STYLE, CURRENT_TEXT_STYLE

    if theme_name and theme_name in THEMES:
        CURRENT_THEME = theme_name
    if border_style and border_style in BORDER_SETS:
        CURRENT_BORDER_STYLE = border_style
    if text_style and text_style in TEXT_STYLES:
        CURRENT_TEXT_STYLE = text_style

    palette = THEMES[CURRENT_THEME]
    self_mod = sys.modules[__name__]
    for key, val in palette.items():
        new_val = list(val) if isinstance(val, list) else str(val)
        setattr(self_mod, key, new_val)

    # Propagate updated color bindings into already-imported TUI submodules
    for mod_name, mod in list(sys.modules.items()):
        if not mod_name.startswith("openui_vi.tui.") or mod is None or mod is self_mod:
            continue
        for key in palette:
            if hasattr(mod, key):
                val = palette[key]
                setattr(mod, key, list(val) if isinstance(val, list) else str(val))

    return CURRENT_THEME, CURRENT_BORDER_STYLE, CURRENT_TEXT_STYLE


def strip_ansi(s: str) -> str:
    return _ANSI_RE.sub("", s)


def char_width(ch: str) -> int:
    if ord(ch) < 32:
        return 0
    if unicodedata.combining(ch):
        return 0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2
    return 1


def visible_len(s: str) -> int:
    clean = strip_ansi(s)
    return sum(char_width(ch) for ch in clean)


def truncate_ansi(s: str, max_w: int, ellipsis: str = "…") -> str:
    if max_w <= 0:
        return ""
    if visible_len(s) <= max_w:
        return s
    ell_w = visible_len(ellipsis) if max_w > 1 else 0
    limit = max(0, max_w - ell_w)

    out: list[str] = []
    cur_w = 0
    i = 0
    n = len(s)
    has_ansi = False
    while i < n:
        m = _ANSI_RE.match(s, i)
        if m:
            out.append(m.group(0))
            has_ansi = True
            i = m.end()
            continue
        ch = s[i]
        cw = char_width(ch)
        if cur_w + cw > limit:
            break
        out.append(ch)
        cur_w += cw
        i += 1
    if max_w > 1 and ell_w:
        out.append(ellipsis)
    if has_ansi:
        out.append(RESET)
    return "".join(out)


def pad_ansi(s: str, width: int) -> str:
    w = visible_len(s)
    if w >= width:
        return s
    return s + (" " * (width - w))


def wrap_plain(text: str, width: int) -> list[str]:
    width = max(4, width)
    out: list[str] = []
    for raw_line in str(text or "").splitlines() or [""]:
        if not raw_line:
            out.append("")
            continue
        cur = ""
        cur_w = 0
        for word in raw_line.split(" "):
            ww = visible_len(word)
            if cur == "":
                if ww <= width:
                    cur = word
                    cur_w = ww
                else:
                    part = ""
                    pw = 0
                    for ch in word:
                        cw = char_width(ch)
                        if pw + cw > width and part:
                            out.append(part)
                            part = ch
                            pw = cw
                        else:
                            part += ch
                            pw += cw
                    cur = part
                    cur_w = pw
            elif cur_w + 1 + ww <= width:
                cur = cur + " " + word
                cur_w += 1 + ww
            else:
                out.append(cur)
                if ww <= width:
                    cur = word
                    cur_w = ww
                else:
                    out.append(truncate_ansi(word, width))
                    cur = ""
                    cur_w = 0
        if cur != "":
            out.append(cur)
    return out or [""]
