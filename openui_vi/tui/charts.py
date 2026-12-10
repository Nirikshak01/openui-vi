"""Unicode Braille (⣿) and Block (█▇▆▅▄▃▂▁) terminal chart renderers."""

from __future__ import annotations

import math
from typing import Any

from .ansi import (
    FG_BORDER,
    FG_GREEN,
    FG_HEADER,
    FG_MUTED,
    FG_RED,
    FG_TEXT,
    RESET,
    SERIES_COLORS,
    pad_ansi,
    truncate_ansi,
    visible_len,
)

# Braille dot bit positions in a 2x4 cell:
# (0,0)=0x01, (0,1)=0x02, (0,2)=0x04, (0,3)=0x40
# (1,0)=0x08, (1,1)=0x10, (1,2)=0x20, (1,3)=0x80
_BRAILLE_MAP = (
    (0x01, 0x08),
    (0x02, 0x10),
    (0x04, 0x20),
    (0x40, 0x80),
)
_BLOCKS = " ▁▂▃▄▅▆▇█"


def _to_float(v: Any) -> float:
    try:
        f = float(v)
        return 0.0 if (math.isnan(f) or math.isinf(f)) else f
    except (TypeError, ValueError):
        return 0.0


def _fmt_num(v: float) -> str:
    if abs(v) >= 1_000_000:
        return f"{v / 1_000_000:.1f}M"
    if abs(v) >= 1_000:
        return f"{v / 1_000:.1f}K"
    if float(v).is_integer():
        return str(int(v))
    return f"{v:.2f}".rstrip("0").rstrip(".")


class BrailleCanvas:
    """2x4 sub-pixel Unicode Braille plotting canvas with per-cell series colors."""

    def __init__(self, char_w: int, char_h: int) -> None:
        self.char_w = max(8, char_w)
        self.char_h = max(3, char_h)
        self.px_w = self.char_w * 2
        self.px_h = self.char_h * 4
        self.grid = [[0] * self.char_w for _ in range(self.char_h)]
        self.colors: list[list[int]] = [[-1] * self.char_w for _ in range(self.char_h)]

    def set_pixel(self, x: int, y: int, color_idx: int = 0) -> None:
        if x < 0 or x >= self.px_w or y < 0 or y >= self.px_h:
            return
        cx = x // 2
        cy = y // 4
        dx = x % 2
        dy = y % 4
        self.grid[cy][cx] |= _BRAILLE_MAP[dy][dx]
        self.colors[cy][cx] = color_idx

    def draw_line(self, x0: int, y0: int, x1: int, y1: int, color_idx: int = 0) -> None:
        dx = abs(x1 - x0)
        dy = abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        while True:
            self.set_pixel(x0, y0, color_idx)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x0 += sx
            if e2 < dx:
                err += dx
                y0 += sy

    def to_lines(self) -> list[str]:
        out: list[str] = []
        for cy in range(self.char_h):
            parts: list[str] = []
            last_c = -99
            for cx in range(self.char_w):
                mask = self.grid[cy][cx]
                cidx = self.colors[cy][cx]
                if mask == 0:
                    if last_c != -1:
                        parts.append(RESET)
                        last_c = -1
                    parts.append(" ")
                else:
                    if cidx != last_c:
                        parts.append(SERIES_COLORS[cidx % len(SERIES_COLORS)])
                        last_c = cidx
                    parts.append(chr(0x2800 + mask))
            if last_c != -1:
                parts.append(RESET)
            out.append("".join(parts))
        return out


def render_line_or_area_chart(
    labels: list[Any],
    series_list: list[tuple[str, list[float]]],
    width: int,
    height: int = 8,
    fill_area: bool = False,
) -> list[str]:
    if not series_list or not any(vals for _, vals in series_list):
        return [f"{FG_MUTED}(no chart data){RESET}"]

    all_vals = [_to_float(v) for _, vals in series_list for v in vals]
    vmin = min(all_vals) if all_vals else 0.0
    vmax = max(all_vals) if all_vals else 1.0
    if vmin > 0 and fill_area:
        vmin = 0.0
    if math.isclose(vmin, vmax):
        vmax = vmin + 1.0

    y_lbl_w = max(len(_fmt_num(vmin)), len(_fmt_num(vmax)), 4)
    plot_w = max(12, width - y_lbl_w - 3)
    canvas = BrailleCanvas(plot_w, height)

    for s_idx, (_sname, vals) in enumerate(series_list):
        if not vals:
            continue
        n = len(vals)
        pts: list[tuple[int, int]] = []
        for i, raw_v in enumerate(vals):
            fv = _to_float(raw_v)
            px = int(round((i / max(1, n - 1)) * (canvas.px_w - 1))) if n > 1 else canvas.px_w // 2
            norm = (fv - vmin) / (vmax - vmin)
            py = int(round((1.0 - norm) * (canvas.px_h - 1)))
            pts.append((px, py))

        for i in range(len(pts)):
            x1, y1 = pts[i]
            if i == 0:
                canvas.set_pixel(x1, y1, s_idx)
            else:
                x0, y0 = pts[i - 1]
                canvas.draw_line(x0, y0, x1, y1, s_idx)
                if fill_area:
                    for fx in range(min(x0, x1), max(x0, x1) + 1):
                        t = (fx - x0) / (x1 - x0) if x1 != x0 else 0.0
                        fy = int(round(y0 + t * (y1 - y0)))
                        for py in range(fy, canvas.px_h):
                            if py % 2 == 0 or py == fy:
                                canvas.set_pixel(fx, py, s_idx)

    plot_lines = canvas.to_lines()
    lines: list[str] = []
    for idx, pl in enumerate(plot_lines):
        if idx == 0:
            yl = _fmt_num(vmax)
        elif idx == len(plot_lines) // 2:
            yl = _fmt_num((vmin + vmax) / 2.0)
        elif idx == len(plot_lines) - 1:
            yl = _fmt_num(vmin)
        else:
            yl = ""
        lines.append(f"{FG_MUTED}{yl:>{y_lbl_w}}{RESET} {FG_BORDER}│{RESET}{pl}")

    axis = (" " * (y_lbl_w + 1)) + f"{FG_BORDER}└" + ("─" * plot_w) + RESET
    lines.append(axis)

    if labels:
        l_first = str(labels[0])
        l_mid = str(labels[len(labels) // 2]) if len(labels) > 2 else ""
        l_last = str(labels[-1]) if len(labels) > 1 else ""
        row_lbl = [" "] * plot_w
        for pos, txt in (
            (0, l_first[:10]),
            (max(0, plot_w // 2 - len(l_mid[:10]) // 2), l_mid[:10]),
            (max(0, plot_w - len(l_last[:10])), l_last[:10]),
        ):
            for k, ch in enumerate(txt):
                if pos + k < plot_w:
                    row_lbl[pos + k] = ch
        lines.append((" " * (y_lbl_w + 2)) + f"{FG_MUTED}{''.join(row_lbl)}{RESET}")

    legend_parts = []
    for s_idx, (sname, _vals) in enumerate(series_list):
        col = SERIES_COLORS[s_idx % len(SERIES_COLORS)]
        legend_parts.append(f"{col}●{RESET} {FG_TEXT}{sname}{RESET}")
    if legend_parts:
        lines.append(truncate_ansi("  " + "   ".join(legend_parts), width))

    return lines


def render_bar_chart(
    labels: list[Any],
    series_list: list[tuple[str, list[float]]],
    width: int,
    height: int = 7,
) -> list[str]:
    if not series_list or not labels:
        return [f"{FG_MUTED}(no bar data){RESET}"]

    n_cats = len(labels)
    n_ser = len(series_list)
    all_vals = [max(0.0, _to_float(v)) for _, vals in series_list for v in vals]
    vmax = max(all_vals) if all_vals else 1.0
    if vmax <= 0:
        vmax = 1.0

    y_lbl_w = max(len(_fmt_num(vmax)), 4)
    avail = max(12, width - y_lbl_w - 3)
    group_w = max(2, avail // max(1, n_cats))
    max_bw = 8 if n_ser == 1 else 5
    bar_w = max(1, min(max_bw, max(1, (group_w - max(2, group_w // 4)) // max(1, n_ser))))

    rows_out: list[str] = []
    for row in range(height, 0, -1):
        row_low = (row - 1) / height * vmax
        row_high = row / height * vmax
        if row == height:
            yl = _fmt_num(vmax)
        elif row == 1:
            yl = "0"
        else:
            yl = ""

        segs: list[str] = []
        for ci in range(n_cats):
            grp: list[str] = []
            for si, (_sn, vals) in enumerate(series_list):
                v = max(0.0, _to_float(vals[ci])) if ci < len(vals) else 0.0
                col = SERIES_COLORS[si % len(SERIES_COLORS)]
                if v >= row_high:
                    ch = "█"
                elif v <= row_low:
                    ch = " "
                else:
                    frac = (v - row_low) / max(1e-9, row_high - row_low)
                    idx = min(8, max(1, int(round(frac * 8))))
                    ch = _BLOCKS[idx]
                grp.append(f"{col}{ch * bar_w}{RESET}" if ch != " " else (" " * bar_w))
            cell = "".join(grp)
            pad_needed = max(0, group_w - n_ser * bar_w)
            segs.append(cell + (" " * pad_needed))
        rows_out.append(f"{FG_MUTED}{yl:>{y_lbl_w}}{RESET} {FG_BORDER}│{RESET}{''.join(segs)}")

    rows_out.append((" " * (y_lbl_w + 1)) + f"{FG_BORDER}└" + ("─" * (n_cats * group_w)) + RESET)
    lbl_segs = [pad_ansi(truncate_ansi(str(lbl), max(2, group_w - 1), ""), group_w) for lbl in labels]
    rows_out.append((" " * (y_lbl_w + 2)) + f"{FG_MUTED}{''.join(lbl_segs)}{RESET}")

    legend_parts = [
        f"{SERIES_COLORS[i % len(SERIES_COLORS)]}■{RESET} {FG_TEXT}{name}{RESET}"
        for i, (name, _) in enumerate(series_list)
    ]
    rows_out.append(truncate_ansi("  " + "   ".join(legend_parts), width))
    return rows_out


def render_horizontal_bar_chart(
    labels: list[Any],
    series_list: list[tuple[str, list[float]]],
    width: int,
) -> list[str]:
    if not labels or not series_list:
        return [f"{FG_MUTED}(no chart data){RESET}"]
    vals = series_list[0][1]
    vmax = max([max(0.0, _to_float(v)) for v in vals] or [1.0]) or 1.0
    lbl_w = min(18, max([visible_len(str(l)) for l in labels] or [6]))
    val_w = max([len(_fmt_num(_to_float(v))) for v in vals] or [3])
    bar_max = max(8, width - lbl_w - val_w - 5)

    lines: list[str] = []
    for i, lbl in enumerate(labels):
        v = max(0.0, _to_float(vals[i])) if i < len(vals) else 0.0
        fill = int(round((v / vmax) * bar_max))
        col = SERIES_COLORS[i % len(SERIES_COLORS)]
        bar = f"{col}{'█' * fill}{RESET}{FG_BORDER}{'░' * (bar_max - fill)}{RESET}"
        ltxt = pad_ansi(truncate_ansi(str(lbl), lbl_w), lbl_w)
        lines.append(f"{FG_TEXT}{ltxt}{RESET} {bar} {FG_HEADER}{_fmt_num(v)}{RESET}")
    return lines


def render_1d_chart(slices: list[tuple[str, float]], width: int, variant: str = "pie") -> list[str]:
    if not slices:
        return [f"{FG_MUTED}(no slices){RESET}"]
    total = sum(max(0.0, v) for _, v in slices) or 1.0
    bar_w = max(14, min(width - 4, 60))

    bar_parts: list[str] = []
    used = 0
    for idx, (_lbl, val) in enumerate(slices):
        col = SERIES_COLORS[idx % len(SERIES_COLORS)]
        if idx == len(slices) - 1:
            seg_w = max(0, bar_w - used)
        else:
            seg_w = max(1, int(round((max(0.0, val) / total) * bar_w))) if val > 0 else 0
            seg_w = min(seg_w, max(0, bar_w - used))
        used += seg_w
        if seg_w > 0:
            bar_parts.append(f"{col}{'█' * seg_w}{RESET}")

    lines = ["".join(bar_parts)]
    for idx, (lbl, val) in enumerate(slices):
        pct = (max(0.0, val) / total) * 100.0
        col = SERIES_COLORS[idx % len(SERIES_COLORS)]
        lines.append(truncate_ansi(f"  {col}●{RESET} {FG_TEXT}{lbl}{RESET}  {FG_MUTED}{_fmt_num(val)} ({pct:.1f}%){RESET}", width))
    return lines


def render_scatter_chart(
    series_list: list[tuple[str, list[tuple[float, float]]]],
    width: int,
    height: int = 8,
) -> list[str]:
    pts_all = [pt for _, pts in series_list for pt in pts]
    if not pts_all:
        return [f"{FG_MUTED}(no scatter points){RESET}"]

    xs = [p[0] for p in pts_all]
    ys = [p[1] for p in pts_all]
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ys), max(ys)
    if math.isclose(xmin, xmax):
        xmax = xmin + 1.0
    if math.isclose(ymin, ymax):
        ymax = ymin + 1.0

    y_lbl_w = max(len(_fmt_num(ymin)), len(_fmt_num(ymax)), 4)
    plot_w = max(12, width - y_lbl_w - 3)
    canvas = BrailleCanvas(plot_w, height)

    for s_idx, (_name, pts) in enumerate(series_list):
        for x, y in pts:
            px = int(round(((x - xmin) / (xmax - xmin)) * (canvas.px_w - 1)))
            py = int(round((1.0 - (y - ymin) / (ymax - ymin)) * (canvas.px_h - 1)))
            canvas.set_pixel(px, py, s_idx)

    lines: list[str] = []
    for idx, pl in enumerate(canvas.to_lines()):
        yl = _fmt_num(ymax) if idx == 0 else (_fmt_num(ymin) if idx == height - 1 else "")
        lines.append(f"{FG_MUTED}{yl:>{y_lbl_w}}{RESET} {FG_BORDER}│{RESET}{pl}")
    lines.append((" " * (y_lbl_w + 1)) + f"{FG_BORDER}└" + ("─" * plot_w) + RESET)
    x_row = f"{_fmt_num(xmin)}" + (" " * max(1, plot_w - len(_fmt_num(xmin)) - len(_fmt_num(xmax)))) + f"{_fmt_num(xmax)}"
    lines.append((" " * (y_lbl_w + 2)) + f"{FG_MUTED}{x_row[:plot_w]}{RESET}")
    return lines


def render_radar_chart(
    labels: list[Any],
    series_list: list[tuple[str, list[float]]],
    width: int,
) -> list[str]:
    return render_bar_chart(labels, series_list, width, height=5)


def render_candlestick_chart(
    labels: list[Any],
    candles: list[Any],
    width: int,
    height: int = 8,
) -> list[str]:
    """Render OHLC candlestick chart using Unicode box-drawing wicks and solid bodies."""
    parsed: list[tuple[float, float, float, float]] = []
    for c in candles:
        if isinstance(c, dict):
            parsed.append((_to_float(c.get("o")), _to_float(c.get("h")), _to_float(c.get("l")), _to_float(c.get("c"))))
        elif isinstance(c, (list, tuple)) and len(c) >= 4:
            parsed.append((_to_float(c[0]), _to_float(c[1]), _to_float(c[2]), _to_float(c[3])))

    if not parsed:
        return [f"{FG_MUTED}(no candlestick data){RESET}"]

    pmin = min(l for _, _, l, _ in parsed)
    pmax = max(h for _, h, _, _ in parsed)
    if math.isclose(pmin, pmax):
        pmax = pmin + 1.0

    y_lbl_w = max(len(_fmt_num(pmin)), len(_fmt_num(pmax)), 5)
    avail = max(12, width - y_lbl_w - 3)
    max_candles = min(len(parsed), avail // 2)
    parsed = parsed[-max_candles:]
    col_step = max(2, avail // max(1, len(parsed)))

    rows_out: list[str] = []
    for row in range(height, 0, -1):
        r_low = pmin + ((row - 1) / height) * (pmax - pmin)
        r_high = pmin + (row / height) * (pmax - pmin)
        yl = _fmt_num(pmax) if row == height else (_fmt_num(pmin) if row == 1 else "")
        segs: list[str] = []
        for o, h, l, c in parsed:
            col = FG_GREEN if c >= o else FG_RED
            body_lo, body_hi = min(o, c), max(o, c)
            if body_hi >= r_low and body_lo <= r_high:
                ch = f"{col}█{RESET}"
            elif h >= r_low and l <= r_high:
                ch = f"{col}│{RESET}"
            else:
                ch = " "
            segs.append(ch + (" " * (col_step - 1)))
        rows_out.append(f"{FG_MUTED}{yl:>{y_lbl_w}}{RESET} {FG_BORDER}│{RESET}{''.join(segs)}")

    rows_out.append((" " * (y_lbl_w + 1)) + f"{FG_BORDER}└" + ("─" * (len(parsed) * col_step)) + RESET)
    if labels:
        l0 = str(labels[0])[:8]
        l1 = str(labels[-1])[:8]
        span = len(parsed) * col_step
        xrow = l0 + (" " * max(1, span - len(l0) - len(l1))) + l1
        rows_out.append((" " * (y_lbl_w + 2)) + f"{FG_MUTED}{xrow[:span]}{RESET}")
    rows_out.append(f"  {FG_GREEN}█{RESET} {FG_TEXT}Bullish{RESET}   {FG_RED}█{RESET} {FG_TEXT}Bearish{RESET}")
    return rows_out
