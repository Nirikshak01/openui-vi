"""Command Palette & clean NeoSQL-style Chat Pane formatter for openui-vi."""

from __future__ import annotations

from typing import Any

from .ansi import (
    BG_FOCUS,
    BG_SURFACE,
    BOLD,
    FG_ACCENT,
    FG_BORDER,
    FG_CYAN,
    FG_GREEN,
    FG_HEADER,
    FG_MUTED,
    FG_SUBTITLE,
    FG_TEXT,
    FG_YELLOW,
    RESET,
    pad_ansi,
    strip_ansi,
    truncate_ansi,
    wrap_plain,
)

_SPINNER = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")

PALETTE_ITEMS: tuple[tuple[str, str, str], ...] = (
    ("Setup & Theme Studio", ":setup", ":setup"),
    ("Cycle Color Theme", ":theme", ":theme"),
    ("Toggle Border (Rounded / Sharp)", ":border", ":border"),
    ("Cycle Text Color Style", ":style", ":style"),
    ("Components Gallery", ":components", ":components"),
    ("Skills Registry", ":skills", ":skills"),
    ("Config & Key Source", ":config", ":config"),
    ("Toggle Trace Steps", "t", "key:t"),
    ("Source & JSON Inspector", "e", "key:e"),
    ("Toggle Raw OpenUI Lang", "r", "key:r"),
    ("Run Offline Demo", ":demo", ":demo"),
    ("Which-Key Help", "?", "key:?"),
    ("Quit viframe", ":q", ":q"),
)


def build_palette_lines(selected_idx: int, width: int = 58) -> list[str]:
    inner_w = max(28, width - 4)
    lines: list[str] = [
        f"{FG_MUTED}↑/↓ move · Enter run · Esc close{RESET}",
        "",
    ]
    for idx, (label, hint, _cmd) in enumerate(PALETTE_ITEMS):
        sel = idx == selected_idx
        marker = "▸ " if sel else "  "
        gap = max(2, inner_w - len(marker) - len(label) - len(hint))
        row_txt = f"{marker}{label}{' ' * gap}{hint}"
        if sel:
            lines.append(f"{BG_FOCUS}{BOLD}{pad_ansi(truncate_ansi(row_txt, inner_w), inner_w)}{RESET}")
        else:
            lines.append(
                f"{FG_ACCENT if idx == 0 else FG_TEXT}{marker}{label}{RESET}"
                f"{' ' * gap}{FG_MUTED}{hint}{RESET}"
            )
    return lines


def build_clean_chat_lines(
    chat_log: list[Any],
    width: int,
    *,
    model_name: str,
    skill_count: int,
    has_key: bool,
    is_streaming: bool,
    spinner_idx: int,
    search_query: str = "",
) -> list[str]:
    """Render a minimal, crisp NeoSQL-style left chat pane without v0.1 clutter."""
    mode_tag = f"AI · {truncate_ansi(model_name, max(10, width - 8))}" if has_key else "Offline · skills & demo"
    lines: list[str] = [
        f"{FG_GREEN}●{RESET} {BOLD}{FG_HEADER}viframe{RESET} {FG_MUTED}· {skill_count} skills{RESET}",
        f"{FG_MUTED}{mode_tag}{RESET}",
        "",
    ]
    if not chat_log:
        lines.append(f"{FG_MUTED}Press `i` to ask, `Ctrl+P` for palette.{RESET}")

    for entry in chat_log:
        if entry.role == "user":
            for idx, wl in enumerate(wrap_plain(entry.text, max(10, width - 2))):
                prefix = f"{FG_ACCENT}> {RESET}" if idx == 0 else "  "
                lines.append(prefix + f"{BOLD}{FG_TEXT}{wl}{RESET}")
        else:
            skill_tag = f" {FG_CYAN}· {entry.skill_name}{RESET}" if entry.skill_name else ""
            if entry.text:
                first, *rest = wrap_plain(entry.text, max(10, width - 2))
                lines.append(f"{FG_GREEN}✓{RESET}{skill_tag} {FG_TEXT}{first}{RESET}")
                for wl in rest:
                    lines.append(f"  {FG_TEXT}{wl}{RESET}")
            elif is_streaming and entry is chat_log[-1] and entry.stage:
                spin = _SPINNER[spinner_idx % len(_SPINNER)]
                lines.append(f"{FG_YELLOW}{spin}{RESET}{skill_tag} {FG_YELLOW}{truncate_ansi(entry.stage, max(8, width - 10))}...{RESET}")
            else:
                lines.append(f"{FG_GREEN}●{RESET}{skill_tag}")

            if entry.traces:
                if entry.trace_collapsed:
                    lines.append(f"  {FG_MUTED}▸ {len(entry.traces)} trace steps (`t` to expand){RESET}")
                else:
                    for ti, tr in enumerate(entry.traces):
                        branch = "└─" if ti == len(entry.traces) - 1 else "├─"
                        lines.append(f"  {FG_BORDER}{branch}{RESET} {FG_MUTED}{truncate_ansi(tr, max(8, width - 6))}{RESET}")
        lines.append("")

    if search_query:
        qlow = search_query.lower()
        return [
            f"{BG_SURFACE}{l}{RESET}" if qlow in strip_ansi(l).lower() else l
            for l in lines
        ]
    return lines
