"""Zero-flicker synchronized ANSI terminal compositor and raw Vim key reader."""

from __future__ import annotations

import atexit
import os
import re
import select
import shutil
import signal
import sys
import termios
import tty
from typing import Callable

from .ansi import BG_OUTER
from .image import ImageManager, ImagePlacement


class TerminalScreen:
    """Manages alternate screen, raw termios input, diffed ANSI output, and Kitty/Sixel cleanup."""

    def __init__(self, image_manager: ImageManager | None = None) -> None:
        self.image_manager = image_manager
        self._fd = sys.stdin.fileno()
        self._old_termios: list | None = None
        self._active = False
        self._prev_lines: list[str] = []
        self._prev_placements: list[tuple[str, int, int, int, int]] = []
        self._has_kitty_images = False
        self._resize_cb: Callable[[int, int], None] | None = None
        self.cols, self.rows = self.get_size()

    @staticmethod
    def get_size() -> tuple[int, int]:
        sz = shutil.get_terminal_size(fallback=(100, 32))
        return max(40, sz.columns), max(14, sz.lines)

    def enter(self, on_resize: Callable[[int, int], None] | None = None) -> None:
        self._resize_cb = on_resize
        if sys.stdin.isatty():
            self._old_termios = termios.tcgetattr(self._fd)
            tty.setcbreak(self._fd)
        self._active = True
        sys.stdout.write(f"\x1b[?1049h\x1b[?25l\x1b[?1000h\x1b[?1006h{BG_OUTER}\x1b[2J\x1b[H")
        sys.stdout.flush()

        def _handle_winch(_sig, _frame) -> None:
            self.cols, self.rows = self.get_size()
            self._prev_lines = []
            self._prev_placements = []
            if self._resize_cb:
                self._resize_cb(self.cols, self.rows)

        def _handle_term(_sig, _frame) -> None:
            self.exit()
            raise SystemExit(0)

        signal.signal(signal.SIGWINCH, _handle_winch)
        signal.signal(signal.SIGTERM, _handle_term)
        atexit.register(self.exit)

    def exit(self) -> None:
        if not self._active:
            return
        self._active = False
        try:
            if self._has_kitty_images:
                sys.stdout.write("\x1b_Ga=d,d=A,q=2\x1b\\")
            sys.stdout.write("\x1b[?1006l\x1b[?1000l\x1b[0m\x1b[?25h\x1b[?1049l")
            sys.stdout.flush()
        finally:
            if self._old_termios is not None:
                termios.tcsetattr(self._fd, termios.TCSADRAIN, self._old_termios)
                self._old_termios = None

    def clear_kitty_images(self) -> None:
        if self._has_kitty_images:
            sys.stdout.write("\x1b_Ga=d,d=A,q=2\x1b\\")
            self._has_kitty_images = False

    def render_frame(
        self,
        lines: list[str],
        placements: list[ImagePlacement] | None = None,
        force_full: bool = False,
    ) -> None:
        """Render a full frame using synchronized output (\x1b[?2026h) and line diffing."""
        cols, rows = self.get_size()
        self.cols, self.rows = cols, rows
        placements = placements or []

        padded = list(lines[:rows])
        while len(padded) < rows:
            padded.append("")

        out: list[str] = ["\x1b[?2026h"]

        cur_placements = [(p.url, p.screen_row, p.screen_col, p.cols, p.rows) for p in placements]
        proto = self.image_manager.protocol if self.image_manager else "none"
        placements_changed = force_full or (cur_placements != self._prev_placements)

        # Guardrail #1: Clear active Kitty placements whenever images move, scroll, or modal opens
        if proto == "kitty":
            if self._has_kitty_images and (placements_changed or not placements):
                out.append("\x1b_Ga=d,d=A,q=2\x1b\\")
                self._has_kitty_images = False
        elif proto == "sixel" and (self._has_kitty_images or placements):
            force_full = True

        for r_idx in range(rows):
            line = padded[r_idx]
            if force_full or r_idx >= len(self._prev_lines) or self._prev_lines[r_idx] != line:
                out.append(f"\x1b[{r_idx + 1};1H{BG_OUTER}\x1b[2K{line}\x1b[0m")

        self._prev_lines = padded

        # Emit Kitty/Sixel overlay placements at exact (row, col) coordinates
        if proto in ("kitty", "sixel") and placements and (proto == "sixel" or placements_changed):
            for p in placements:
                if p.screen_row < 1 or p.screen_row + p.rows - 1 > rows:
                    continue
                payload = self.image_manager.encode_overlay_placement(p)
                if payload:
                    out.append(f"\x1b[{p.screen_row};{p.screen_col}H{payload}")
                    if proto == "kitty":
                        self._has_kitty_images = True
        self._prev_placements = cur_placements

        out.append("\x1b[?2026l")
        sys.stdout.write("".join(out))
        sys.stdout.flush()

    def read_key_nonblocking(self, timeout: float = 0.03) -> str | None:
        """Read a single key or escape sequence without blocking the asyncio loop."""
        if not sys.stdin.isatty():
            return None
        r, _, _ = select.select([self._fd], [], [], timeout)
        if not r:
            return None

        b0 = os.read(self._fd, 1)
        if not b0:
            return None
        if b0[0] >= 0x80:
            need = 2 if b0[0] < 0xE0 else (3 if b0[0] < 0xF0 else 4)
            buf = b0
            for _ in range(need - 1):
                if select.select([self._fd], [], [], 0.005)[0]:
                    buf += os.read(self._fd, 1)
            return buf.decode("utf-8", errors="replace")
        ch = b0.decode("utf-8", errors="replace")
        if ch != "\x1b":
            if ch in ("\r", "\n"):
                return "CR"
            if ch in ("\x7f", "\b"):
                return "BS"
            if ch == "\t":
                return "TAB"
            if ch == "\x10":
                return "CTRL_P"
            if ch == "\x04":
                return "CTRL_D"
                return "CTRL_D"
            if ch == "\x15":
                return "CTRL_U"
            if ch == "\x03":
                return "CTRL_C"
            return ch

        # Check for escape sequence
        r2, _, _ = select.select([self._fd], [], [], 0.015)
        if not r2:
            return "ESC"

        # Read escape sequence byte-by-byte so back-to-back events are never over-read
        seq_bytes = bytearray()
        for _ in range(32):
            if not select.select([self._fd], [], [], 0.005)[0]:
                break
            nb = os.read(self._fd, 1)
            if not nb:
                break
            seq_bytes.extend(nb)
            b = nb[0]
            # CSI sequence ends at final byte 0x40..0x7E (after '[' and optional '<' / digits / ';')
            if len(seq_bytes) >= 2 and seq_bytes[0] == ord("["):
                if 0x40 <= b <= 0x7E and b not in (ord("["), ord("<")):
                    break
            elif len(seq_bytes) >= 2 and seq_bytes[0] == ord("O"):
                break
            elif len(seq_bytes) == 1 and b not in (ord("["), ord("O")):
                break

        seq = seq_bytes.decode("utf-8", errors="replace")
        if seq == " " or seq == "[32;3u":
            return "ALT_SPACE"
        m_sgr = re.match(r"^\[<(\d+);(\d+);(\d+)([Mm])", seq)
        if m_sgr:
            btn = int(m_sgr.group(1))
            if btn == 64:
                return "SCROLL_UP"
            if btn == 65:
                return "SCROLL_DOWN"
            return None
        if seq == "[Z":
            return "SHIFT_TAB"
        if seq == "[A" or seq == "OA":
            return "UP"
        if seq == "[B" or seq == "OB":
            return "DOWN"
        if seq == "[C" or seq == "OC":
            return "RIGHT"
        if seq == "[D" or seq == "OD":
            return "LEFT"
        if seq == "[5~":
            return "PGUP"
        if seq == "[6~":
            return "PGDN"
        if seq == "[H" or seq == "[1~":
            return "HOME"
        if seq == "[F" or seq == "[4~":
            return "END"
        return "ESC"
