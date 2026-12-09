"""ANSI-aware Unicode display-width utilities and sleek dark-minimalist palette."""

from __future__ import annotations

import re
import unicodedata

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b_G.*?\x1b\\|\x1bP.*?\x1b\\")

RESET = "\x1b[0m"
BOLD = "\x1b[1m"
DIM = "\x1b[2m"
ITALIC = "\x1b[3m"
UNDERLINE = "\x1b[4m"
REVERSE = "\x1b[7m"

# Sleek dark-minimalist palette inspired by clean monochrome Neovim floats
FG_TEXT = "\x1b[38;2;228;228;234m"
FG_MUTED = "\x1b[38;2;130;136;152m"
FG_SUBTITLE = "\x1b[38;2;180;186;200m"
FG_HEADER = "\x1b[38;2;244;244;248m"
FG_ACCENT = "\x1b[38;2;147;197;253m"
FG_CYAN = "\x1b[38;2;147;197;253m"
FG_GREEN = "\x1b[38;2;134;239;172m"
FG_YELLOW = "\x1b[38;2;253;224;138m"
FG_RED = "\x1b[38;2;252;165;165m"
FG_ORANGE = "\x1b[38;2;253;186;116m"
FG_BORDER = "\x1b[38;2;82;86;102m"
FG_CARD_BORDER = "\x1b[38;2;110;116;136m"

BG_OUTER = "\x1b[48;2;13;16;23m"
BG_DARK = "\x1b[48;2;13;16;23m"
BG_SURFACE = "\x1b[48;2;20;24;34m"
BG_PRIMARY = "\x1b[48;2;228;228;234m\x1b[38;2;18;19;24m"
BG_FOCUS = "\x1b[48;2;228;228;234m\x1b[38;2;18;19;24m"
BG_DANGER = "\x1b[48;2;127;29;29m\x1b[38;2;254;226;226m"
BG_SUCCESS = "\x1b[48;2;24;54;38m\x1b[38;2;134;239;172m"
BG_WARN = "\x1b[48;2;66;48;20m\x1b[38;2;253;224;138m"
BG_INFO = "\x1b[48;2;28;44;68m\x1b[38;2;147;197;253m"
BG_NEUTRAL = "\x1b[48;2;42;45;56m\x1b[38;2;203;213;225m"

SERIES_COLORS = [
    "\x1b[38;2;147;197;253m",
    "\x1b[38;2;134;239;172m",
    "\x1b[38;2;253;224;138m",
    "\x1b[38;2;196;181;253m",
    "\x1b[38;2;103;232;249m",
    "\x1b[38;2;252;165;165m",
]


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
