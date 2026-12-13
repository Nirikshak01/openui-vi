"""Extracted extra Phase 2 OpenUI widgets (Calendar, FunnelChart, Skeleton, Citation, ToolCall)."""

from __future__ import annotations

import calendar as _cal
from typing import Any

from .ansi import BG_PRIMARY, BOLD, FG_ACCENT, FG_BORDER, FG_HEADER, FG_MUTED, FG_TEXT, RESET, pad_ansi, truncate_ansi


def render_funnel_chart(labels: list[Any], raw_vals: list[Any], width: int) -> list[str]:
    vals = [float(v) if isinstance(v, (int, float)) else 0.0 for v in raw_vals]
    vmax = max(vals) if vals else 1.0
    if vmax <= 0:
        vmax = 1.0
    bar_max = max(8, width - 22)
    out_f: list[str] = []
    for lbl, val in zip(labels, vals):
        bw = max(2, int(round((val / vmax) * bar_max)))
        pad_l = (bar_max - bw) // 2
        lbl_s = pad_ansi(truncate_ansi(str(lbl), 14), 14)
        out_f.append(f"{FG_MUTED}{lbl_s}{RESET} {' ' * pad_l}{FG_ACCENT}{'█' * bw}{RESET} {FG_MUTED}{val:g}{RESET}")
    return out_f or [f"{FG_MUTED}(empty funnel){RESET}"]


def render_skeleton(label: str, width: int) -> list[str]:
    bar_w = max(8, min(28, width - 6))
    half = bar_w // 2
    third = bar_w // 3
    rest = max(1, bar_w - half - third)
    return [f"{FG_BORDER}{'▓' * half}{'▒' * third}{'░' * rest}{RESET} {FG_MUTED}{label}{RESET}"]


def render_citation(title: str, url: str, width: int) -> list[str]:
    suffix = f" {FG_MUTED}({url}){RESET}" if url else ""
    return [truncate_ansi(f"{FG_ACCENT}[↗]{RESET} {FG_TEXT}{title}{RESET}{suffix}", width)]


def render_tool_status(name: str, status: str, width: int) -> list[str]:
    return [truncate_ansi(f"{FG_ACCENT}⚙ {name}{RESET} {FG_MUTED}· {status}{RESET}", width)]


def render_calendar(year: int, month: int, selected_day: int = 0) -> list[str]:
    month = max(1, min(12, month))
    cal_lines = [
        f"{BOLD}{FG_HEADER}{_cal.month_name[month]} {year}{RESET}",
        f"{FG_MUTED}Mo Tu We Th Fr Sa Su{RESET}",
    ]
    for week in _cal.monthcalendar(year, month):
        cells = []
        for d in week:
            if d == 0:
                cells.append("  ")
            elif d == selected_day:
                cells.append(f"{BG_PRIMARY}{d:2d}{RESET}")
            else:
                cells.append(f"{FG_TEXT}{d:2d}{RESET}")
        cal_lines.append(" ".join(cells))
    return cal_lines
