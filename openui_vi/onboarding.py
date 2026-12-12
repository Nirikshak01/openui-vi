"""Centered full-screen Setup & Live Theme/Appearance Studio for openui-vi / viframe."""

from __future__ import annotations

import getpass
import os
import select
import shutil
import sys
import termios
import tty
from typing import Callable

from .config import (
    DEFAULT_BASE_URL,
    DEFAULT_BORDER_STYLE,
    DEFAULT_MODEL,
    DEFAULT_TEXT_STYLE,
    DEFAULT_THEME,
    AppConfig,
    get_config_path,
    load_user_config,
    save_user_config,
)
from .lang import evaluate_program, parse_program
from .tui import ansi as tui_ansi
from .tui.ansi import BOLD, DIM, RESET, apply_theme, pad_ansi, truncate_ansi, visible_len
from .tui.components import render_document
from .tui.themes import BORDER_STYLE_NAMES, TEXT_STYLE_NAMES, THEME_NAMES


def should_run_onboarding(force: bool = False) -> bool:
    if force:
        return True
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return False
    cfg_path = get_config_path()
    return not cfg_path.is_file()


def _read_key_seq(fd: int) -> str:
    b = os.read(fd, 1)
    if not b:
        return ""
    if b == b"\x1b":
        r, _, _ = select.select([fd], [], [], 0.04)
        if not r:
            return "ESC"
        seq = os.read(fd, 8)
        if seq.startswith(b"[A"):
            return "UP"
        if seq.startswith(b"[B"):
            return "DOWN"
        if seq.startswith(b"[C"):
            return "RIGHT"
        if seq.startswith(b"[D"):
            return "LEFT"
        if seq.startswith(b"[Z"):
            return "SHIFT_TAB"
        return "ESC"
    if b in (b"\r", b"\n"):
        return "ENTER"
    if b == b"\t":
        return "TAB"
    if b in (b"\x7f", b"\x08"):
        return "BACKSPACE"
    if b == b"\x13":
        return "CTRL_S"
    if b == b"\x03":
        return "CTRL_C"
    if b == b"\x15":
        return "CTRL_U"
    try:
        return b.decode("utf-8", errors="ignore")
    except Exception:
        return ""


def render_setup_frame(
    *,
    cols: int,
    rows: int,
    fields: dict[str, str],
    cursor_idx: int,
    editing_text: bool,
    save_notice: str = "",
) -> list[str]:
    """Render the centered Setup & Theme Studio frame into screen lines (testable pure function)."""
    theme = fields["theme"]
    border_style = fields["border_style"]
    text_style = fields["text_style"]
    apply_theme(theme, border_style=border_style, text_style=text_style)

    bs = tui_ansi.get_border_set()
    bg_outer = tui_ansi.BG_OUTER
    bg_surf = tui_ansi.BG_SURFACE
    fg_txt = tui_ansi.FG_TEXT
    fg_hdr = tui_ansi.FG_HEADER
    fg_mut = tui_ansi.FG_MUTED
    fg_acc = tui_ansi.FG_ACCENT
    fg_cyn = tui_ansi.FG_CYAN
    fg_grn = tui_ansi.FG_GREEN
    fg_ylw = tui_ansi.FG_YELLOW
    fg_red = tui_ansi.FG_RED
    fg_brd = tui_ansi.FG_CARD_BORDER
    bg_pri = tui_ansi.BG_PRIMARY
    bg_foc = tui_ansi.BG_FOCUS

    box_w = max(62, min(102, cols - 4))
    inner_w = box_w - 4
    left_w = max(32, min(48, (inner_w - 3) // 2))
    right_w = max(24, inner_w - left_w - 3)

    # Build live OpenUI preview block for the right column
    preview_prog = f"""root = Card([hdr, txt1, txt2, tags, div, flow])
hdr = CardHeader("Live Theme Preview", "{theme} · {border_style} · {text_style}")
txt1 = TextContent("Primary headline & vibrant tokens", "large")
txt2 = TextContent("Secondary readable body text in terminal", "small")
tags = Tags(["{theme}", "{border_style}", "{text_style}"])
div = Divider("Pipeline")
flow = Flow([["Input", "AI", "stream"], ["AI", "UI", "render"]], [["Input", "Prompt"], ["AI", "Gateway"], ["UI", "OpenUI"]])"""
    parsed = parse_program(preview_prog)
    ev = evaluate_program(parsed)
    preview_blk, _ = render_document(ev, right_w, {}, {}, {}, {})

    swatch_line = (
        f"{fg_acc}■ accent  {fg_grn}■ ok  {fg_ylw}■ warn  {fg_red}■ err  {fg_cyn}■ info{RESET}"
    )
    preview_lines = list(preview_blk.lines) + ["", swatch_line]

    # Build left column form rows
    key_raw = fields["api_key"]
    masked_key = ("•" * min(16, len(key_raw))) if key_raw else "(empty — local skills & demo)"

    form_items = [
        ("profile_name", "Name", fields["profile_name"] or "default", "text"),
        ("api_key", "API Key", masked_key, "secret"),
        ("base_url", "Base URL", fields["base_url"], "text"),
        ("model", "Model", fields["model"], "text"),
        ("theme", "Theme", f"◀ {theme} ▶", "cycle"),
        ("border_style", "Border", f"◀ {border_style} ▶", "cycle"),
        ("text_style", "Text Style", f"◀ {text_style} ▶", "cycle"),
        ("save", "Action", " Save & Launch viframe ", "button"),
    ]

    left_lines: list[str] = [
        f"{BOLD}{fg_hdr}Configuration & Appearance{RESET}",
        f"{fg_mut}↑/↓ move · ←/→ cycle · Enter edit/save{RESET}",
        "",
    ]

    for idx, (fkey, label, val_display, kind) in enumerate(form_items):
        focused = idx == cursor_idx
        if kind == "button":
            btn = f"{bg_pri}{BOLD}{val_display}{RESET}" if focused else f"{bg_surf}{fg_acc} [{val_display.strip()}] {RESET}"
            left_lines.append("")
            left_lines.append(f"  {btn}")
            continue

        lbl_txt = f"{label:<10}"
        val_max = max(10, left_w - 15)
        if focused and editing_text and kind in ("text", "secret"):
            raw_edit = key_raw if kind == "secret" else fields[fkey]
            shown = ("•" * min(14, len(raw_edit))) if kind == "secret" else raw_edit
            val_str = truncate_ansi(shown + "█", val_max)
            row = f"{fg_acc}{BOLD}❯ {lbl_txt}{RESET} {bg_foc} {pad_ansi(val_str, val_max)} {RESET}"
        elif focused:
            val_str = truncate_ansi(val_display, val_max)
            pill = f"{bg_surf}{BOLD}{fg_cyn}{val_str}{RESET}"
            row = f"{fg_acc}{BOLD}❯ {lbl_txt}{RESET} {pill}"
        else:
            val_str = truncate_ansi(val_display, val_max)
            col = fg_acc if kind == "cycle" else fg_txt
            row = f"  {fg_mut}{lbl_txt}{RESET} {col}{val_str}{RESET}"
        left_lines.append(row)

    left_lines.append("")
    if save_notice:
        left_lines.append(f"{fg_ylw}{truncate_ansi(save_notice, left_w)}{RESET}")
    else:
        left_lines.append(f"{fg_mut}Themes: {len(THEME_NAMES)} · Env exports override{RESET}")

    body_h = max(len(left_lines), len(preview_lines), 14)
    while len(left_lines) < body_h:
        left_lines.append("")
    while len(preview_lines) < body_h:
        preview_lines.append("")

    card_lines: list[str] = []
    title_lbl = f" ▣ openui-vi v2 · Setup & Theme Studio "
    rem_top = max(0, box_w - 3 - visible_len(title_lbl))
    card_lines.append(
        f"{bg_outer}{fg_brd}{bs.tl}{bs.h}{BOLD}{fg_acc}{title_lbl}{RESET}{bg_outer}{fg_brd}{bs.h * rem_top}{bs.tr}{RESET}"
    )

    for r in range(body_h):
        lp = pad_ansi(truncate_ansi(left_lines[r], left_w), left_w)
        rp = pad_ansi(truncate_ansi(preview_lines[r], right_w), right_w)
        card_lines.append(
            f"{bg_outer}{fg_brd}{bs.v}{RESET}{bg_outer} {lp} {fg_brd}{bs.v}{RESET}{bg_outer} {rp} {fg_brd}{bs.v}{RESET}"
        )

    footer_txt = " [Tab/↑↓] Field  [←/→] Theme/Style  [Enter] Edit/Save  [Ctrl+S] Launch  [Esc] Cancel "
    ft_trunc = truncate_ansi(footer_txt, box_w - 4)
    rem_bot = max(0, box_w - 3 - visible_len(ft_trunc))
    card_lines.append(
        f"{bg_outer}{fg_brd}{bs.bl}{bs.h}{DIM}{fg_mut}{ft_trunc}{RESET}{bg_outer}{fg_brd}{bs.h * rem_bot}{bs.br}{RESET}"
    )

    # Center vertically and horizontally inside (cols x rows)
    left_pad = max(0, (cols - box_w) // 2)
    top_pad = max(0, (rows - len(card_lines)) // 2)

    screen_out: list[str] = []
    blank_line = f"{bg_outer}{' ' * cols}{RESET}"
    for _ in range(top_pad):
        screen_out.append(blank_line)
    for cl in card_lines:
        if len(screen_out) >= rows:
            break
        right_pad = max(0, cols - left_pad - box_w)
        screen_out.append(f"{bg_outer}{' ' * left_pad}{cl}{bg_outer}{' ' * right_pad}{RESET}")
    while len(screen_out) < rows:
        screen_out.append(blank_line)
    return screen_out[:rows]


def run_tui_setup(config: AppConfig | None = None) -> AppConfig:
    """Run the centered full-screen interactive setup & theme studio in raw terminal mode."""
    existing = load_user_config()
    fields = {
        "profile_name": str(existing.get("profile_name") or (config.profile_name if config else "default")),
        "api_key": str(existing.get("api_key") or (config.get_api_key() if config else "") or ""),
        "base_url": str(existing.get("base_url") or (config.base_url if config else DEFAULT_BASE_URL)),
        "model": str(existing.get("model") or (config.model if config else DEFAULT_MODEL)),
        "theme": str(existing.get("theme") or (config.theme if config else DEFAULT_THEME)),
        "border_style": str(existing.get("border_style") or (config.border_style if config else DEFAULT_BORDER_STYLE)),
        "text_style": str(existing.get("text_style") or (config.text_style if config else DEFAULT_TEXT_STYLE)),
    }
    if fields["theme"] not in THEME_NAMES:
        fields["theme"] = DEFAULT_THEME
    if fields["border_style"] not in BORDER_STYLE_NAMES:
        fields["border_style"] = DEFAULT_BORDER_STYLE
    if fields["text_style"] not in TEXT_STYLE_NAMES:
        fields["text_style"] = DEFAULT_TEXT_STYLE

    field_keys = ["profile_name", "api_key", "base_url", "model", "theme", "border_style", "text_style", "save"]
    cursor_idx = 4  # Highlight Theme right away or start at Name; 0=Name, let's start at 0 so user sees all fields clearly
    cursor_idx = 0
    editing_text = False
    save_notice = ""
    cancelled = False

    fd = sys.stdin.fileno()
    old_attrs = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        sys.stdout.write("\x1b[?1049h\x1b[?25l")
        sys.stdout.flush()

        while True:
            tsize = shutil.get_terminal_size((100, 32))
            lines = render_setup_frame(
                cols=tsize.columns,
                rows=tsize.lines,
                fields=fields,
                cursor_idx=cursor_idx,
                editing_text=editing_text,
                save_notice=save_notice,
            )
            frame = "\x1b[?2026h\x1b[H" + "\r\n".join(lines) + "\x1b[?2026l"
            sys.stdout.write(frame)
            sys.stdout.flush()

            key = _read_key_seq(fd)
            if not key:
                continue
            cur_field = field_keys[cursor_idx]

            if key == "CTRL_C":
                cancelled = True
                break
            if key == "CTRL_S":
                break
            if editing_text:
                if key in ("ENTER", "ESC"):
                    editing_text = False
                elif key == "TAB":
                    editing_text = False
                    cursor_idx = (cursor_idx + 1) % len(field_keys)
                elif key == "BACKSPACE":
                    fields[cur_field] = fields[cur_field][:-1]
                elif key == "CTRL_U":
                    fields[cur_field] = ""
                elif len(key) == 1 and key.isprintable():
                    fields[cur_field] += key
                continue

            if key in ("ESC", "q"):
                cancelled = True
                break
            elif key in ("UP", "k", "SHIFT_TAB"):
                cursor_idx = (cursor_idx - 1) % len(field_keys)
            elif key in ("DOWN", "j", "TAB"):
                cursor_idx = (cursor_idx + 1) % len(field_keys)
            elif key in ("LEFT", "RIGHT", "h", "l", " "):
                step = -1 if key in ("LEFT", "h") else 1
                if cur_field == "theme":
                    i = THEME_NAMES.index(fields["theme"])
                    fields["theme"] = THEME_NAMES[(i + step) % len(THEME_NAMES)]
                elif cur_field == "border_style":
                    i = BORDER_STYLE_NAMES.index(fields["border_style"])
                    fields["border_style"] = BORDER_STYLE_NAMES[(i + step) % len(BORDER_STYLE_NAMES)]
                elif cur_field == "text_style":
                    i = TEXT_STYLE_NAMES.index(fields["text_style"])
                    fields["text_style"] = TEXT_STYLE_NAMES[(i + step) % len(TEXT_STYLE_NAMES)]
            elif key == "ENTER":
                if cur_field == "save":
                    break
                elif cur_field in ("profile_name", "api_key", "base_url", "model"):
                    editing_text = True
                elif cur_field in ("theme", "border_style", "text_style"):
                    # Advance cursor or cycle
                    cursor_idx = (cursor_idx + 1) % len(field_keys)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_attrs)
        sys.stdout.write("\x1b[?25h\x1b[?1049l")
        sys.stdout.flush()

    if cancelled:
        return config or AppConfig.from_sources()

    saved_path = save_user_config(
        {
            "profile_name": fields["profile_name"] or "default",
            "api_key": fields["api_key"] or None,
            "base_url": fields["base_url"] or DEFAULT_BASE_URL,
            "model": fields["model"] or DEFAULT_MODEL,
            "theme": fields["theme"],
            "border_style": fields["border_style"],
            "text_style": fields["text_style"],
        }
    )
    if saved_path is None and sys.stderr.isatty():
        sys.stderr.write("Note: Could not write config file (disk full?); using settings for this session.\n")

    return AppConfig.from_sources(
        profile_name=fields["profile_name"] or "default",
        api_key=fields["api_key"] or None,
        base_url=fields["base_url"] or DEFAULT_BASE_URL,
        model=fields["model"] or DEFAULT_MODEL,
        theme=fields["theme"],
        border_style=fields["border_style"],
        text_style=fields["text_style"],
        image_protocol=config.image_protocol if config else "auto",
    )


def run_onboarding(
    config: AppConfig | None = None,
    *,
    input_fn: Callable[[str], str] | None = None,
    secret_fn: Callable[[str], str] | None = None,
    output_fn: Callable[[str], None] | None = None,
) -> AppConfig:
    """Launch centered TUI setup in interactive terminals, or line-prompt fallback when mocked."""
    if input_fn is None and secret_fn is None and output_fn is None and sys.stdin.isatty() and sys.stdout.isatty():
        return run_tui_setup(config)

    in_fn = input_fn or input
    sec_fn = secret_fn or getpass.getpass
    out_fn = output_fn or print

    existing = load_user_config()
    cur_name = existing.get("profile_name") or (config.profile_name if config else "default")
    cur_url = existing.get("base_url") or (config.base_url if config else DEFAULT_BASE_URL)
    cur_model = existing.get("model") or (config.model if config else DEFAULT_MODEL)
    cur_theme = existing.get("theme") or (config.theme if config else DEFAULT_THEME)
    cur_border = existing.get("border_style") or (config.border_style if config else DEFAULT_BORDER_STYLE)
    cur_text = existing.get("text_style") or (config.text_style if config else DEFAULT_TEXT_STYLE)
    cur_key = existing.get("api_key") or (config.get_api_key() if config else None)

    name_in = in_fn(f"1. Profile Name [{cur_name}]: ").strip()
    profile_name = name_in or str(cur_name)

    key_hint = "configured (Enter to keep)" if cur_key else "optional — Enter for local skills/demo"
    key_in = sec_fn(f"2. API Key [{key_hint}]: ").strip()
    api_key = key_in or cur_key

    url_in = in_fn(f"3. Base URL [{cur_url}]: ").strip()
    base_url = url_in or str(cur_url)

    model_in = in_fn(f"4. Model [{cur_model}]: ").strip()
    model = model_in or str(cur_model)

    theme_in = in_fn(f"5. Theme ({'/'.join(THEME_NAMES)}) [{cur_theme}]: ").strip().lower()
    theme = theme_in if theme_in in THEME_NAMES else str(cur_theme)

    border_in = in_fn(f"6. Border Style ({'/'.join(BORDER_STYLE_NAMES)}) [{cur_border}]: ").strip().lower()
    border_style = border_in if border_in in BORDER_STYLE_NAMES else str(cur_border)

    save_user_config(
        {
            "profile_name": profile_name,
            "api_key": api_key,
            "base_url": base_url,
            "model": model,
            "theme": theme,
            "border_style": border_style,
            "text_style": cur_text,
        }
    )
    out_fn(f"Saved profile '{profile_name}' ({theme} / {border_style}).")

    return AppConfig.from_sources(
        profile_name=profile_name,
        api_key=api_key,
        base_url=base_url,
        model=model,
        theme=theme,
        border_style=border_style,
        text_style=cur_text,
        image_protocol=config.image_protocol if config else "auto",
    )
