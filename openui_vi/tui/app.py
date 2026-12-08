"""Fullscreen Vim-native TUI application with navigation stack, overlays, and live streaming."""

from __future__ import annotations

import asyncio
import copy
import json
from dataclasses import dataclass, field
from typing import Any

from ..config import AppConfig
from ..demo import (
    DEMO_ANIME_PROGRAM,
    build_demo_anime_detail,
    build_demo_math_program,
    build_demo_ops_program,
    register_demo_images,
    stream_text_chunks,
)
from ..gateway import stream_gateway_with_tools
from ..lang import StreamingParser, evaluate_program, merge_statements, parse_program, validate_field
from ..lang.evaluator import ActionStep, ActionValue, ElementNode
from ..prompt import build_system_prompt
from ..tools.router import execute_tool
from ..tools.system import copy_to_clipboard, open_url
from .ansi import (
    BG_DARK,
    BG_FOCUS,
    BG_OUTER,
    BG_PRIMARY,
    BG_SURFACE,
    BOLD,
    DIM,
    FG_ACCENT,
    FG_BORDER,
    FG_CYAN,
    FG_GREEN,
    FG_HEADER,
    FG_MUTED,
    FG_RED,
    FG_SUBTITLE,
    FG_TEXT,
    FG_YELLOW,
    RESET,
    pad_ansi,
    truncate_ansi,
    visible_len,
)
from .components import Focusable, ImageSlot, ModalSpec, RenderedBlock, render_document, render_node, RenderContext
from .image import ImageManager, ImagePlacement
from .terminal import TerminalScreen

_SPINNER = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")


@dataclass
class ViewState:
    title: str
    program_text: str
    state: dict[str, Any] = field(default_factory=dict)
    form_state: dict[str, Any] = field(default_factory=dict)
    page_fields: dict[str, Any] = field(default_factory=dict)
    scroll_y: int = 0
    focus_idx: int = 0
    messages: list[dict[str, Any]] = field(default_factory=list)


class OpenUIViApp:
    """Interactive Vim-native TUI OS for OpenUI Lang 1.0."""

    def __init__(self, config: AppConfig, demo_mode: str | None = None) -> None:
        self.config = config
        self.demo_mode = demo_mode
        self.running = False
        self.need_redraw = True
        self.raw_mode = False

        self.image_manager = ImageManager(
            cache_dir=config.cache_dir,
            protocol=config.image_protocol,
            on_loaded=lambda _url: self._mark_dirty(),
        )
        if demo_mode:
            register_demo_images(self.image_manager)

        self.screen = TerminalScreen(image_manager=self.image_manager)
        self.stack: list[ViewState] = []

        self.title = "openui-vi"
        self.status_text = "Ready"
        self.is_streaming = False
        self.error_message: str | None = None
        self.toast_message: str | None = None
        self.spinner_idx = 0

        self.stream_parser = StreamingParser()
        self.state_store: dict[str, Any] = {}
        self.form_state: dict[str, dict[str, dict[str, Any]]] = {}
        self.page_fields: dict[str, dict[str, Any]] = {}
        self.validation_errors: dict[str, str] = {}
        self.query_cache: dict[str, Any] = {}
        self.mutation_states: dict[str, dict[str, Any]] = {}

        self.scroll_y = 0
        self.focus_idx = 0
        self.focusables: list[Focusable] = []
        self.doc_lines: list[str] = []
        self.doc_images: list[ImageSlot] = []
        self.active_modal: ModalSpec | None = None

        # Bottom inline mode: None | "prompt" | "input"
        self.bottom_mode: str | None = None
        self.bottom_label: str = ""
        self.bottom_buffer: str = ""
        self.bottom_target: Focusable | None = None

        # Select overlay picker
        self.select_target: Focusable | None = None
        self.select_idx: int = 0

        self.messages: list[dict[str, Any]] = []
        self._stream_task: asyncio.Task | None = None
        self._last_g = False
        self._pending_patch_base: str | None = None

    def _mark_dirty(self) -> None:
        self.need_redraw = True

    def _push_history(self) -> None:
        self.stack.append(
            ViewState(
                title=self.title,
                program_text=self.stream_parser.buffer,
                state=copy.deepcopy(self.state_store),
                form_state=copy.deepcopy(self.form_state),
                page_fields=copy.deepcopy(self.page_fields),
                scroll_y=self.scroll_y,
                focus_idx=self.focus_idx,
                messages=copy.deepcopy(self.messages),
            )
        )

    def _pop_history(self) -> bool:
        if not self.stack:
            return False
        self._cancel_stream()
        prev = self.stack.pop()
        self.title = prev.title
        self.state_store = prev.state
        self.form_state = prev.form_state
        self.page_fields = prev.page_fields
        self.scroll_y = prev.scroll_y
        self.focus_idx = prev.focus_idx
        self.messages = prev.messages
        self.error_message = None
        self.status_text = "Returned"
        self.stream_parser = StreamingParser()
        self.stream_parser.push(prev.program_text, is_final=True)
        self.need_redraw = True
        return True

    def _cancel_stream(self) -> None:
        if self._stream_task and not self._stream_task.done():
            self._stream_task.cancel()
        self._stream_task = None
        self.is_streaming = False

    def _start_new_stream(self, title: str, push_stack: bool = False) -> None:
        if push_stack and self.stream_parser.buffer.strip():
            self._push_history()
        self._cancel_stream()
        self.title = title
        self.stream_parser = StreamingParser()
        self.state_store = {}
        self.form_state = {}
        self.page_fields = {}
        self.validation_errors = {}
        self.query_cache = {}
        self.mutation_states = {}
        self.scroll_y = 0
        self.focus_idx = 0
        self.error_message = None
        self.is_streaming = True
        self.status_text = "Streaming..."
        self.need_redraw = True

    def launch_prompt(self, user_prompt: str, edit_mode: bool = False, push_stack: bool = False) -> None:
        if self.demo_mode:
            self._launch_demo_for_prompt(user_prompt, push_stack=push_stack)
            return

        if edit_mode and self.stream_parser.buffer.strip():
            self._pending_patch_base = self.stream_parser.buffer
            self._cancel_stream()
            self.is_streaming = True
            self.status_text = "Patching UI..."
            patch_parser = StreamingParser()
            sys_prompt = build_system_prompt(edit_mode=True)
            msgs = [{"role": "system", "content": sys_prompt}] + self.messages[1:] + [
                {
                    "role": "user",
                    "content": f"Current program:\n```\n{self._pending_patch_base}\n```\n\nUser refinement: {user_prompt}",
                }
            ]

            def on_delta(d: str) -> None:
                patch_parser.push(d, is_final=False)
                self.need_redraw = True

            def on_done(full_patch: str) -> None:
                merged = merge_statements(self._pending_patch_base or "", full_patch)
                self._pending_patch_base = None
                self.stream_parser = StreamingParser()
                self.stream_parser.push(merged, is_final=True)
                self.messages.append({"role": "user", "content": user_prompt})
                self.messages.append({"role": "assistant", "content": merged})
                self.is_streaming = False
                self.status_text = "Patched"
                self.need_redraw = True

            def on_error(err: str) -> None:
                self._pending_patch_base = None
                self.is_streaming = False
                self.error_message = err
                self.status_text = "Error"
                self.need_redraw = True

            self._stream_task = asyncio.create_task(
                stream_gateway_with_tools(
                    self.config,
                    msgs,
                    on_delta=on_delta,
                    on_status=lambda s: setattr(self, "status_text", s) or self._mark_dirty(),
                    on_done=on_done,
                    on_error=on_error,
                )
            )
            return

        self._start_new_stream(truncate_ansi(user_prompt, 48), push_stack=push_stack)
        self.status_text = "Thinking / Running tools..."
        self.messages = [
            {"role": "system", "content": build_system_prompt(edit_mode=False)},
            {"role": "user", "content": user_prompt},
        ]

        def on_delta(d: str) -> None:
            self.stream_parser.push(d, is_final=False)
            self.need_redraw = True

        def on_done(_full: str) -> None:
            self.stream_parser.finish()
            self.is_streaming = False
            self.status_text = "Ready"
            self.need_redraw = True
            asyncio.create_task(self._run_pending_queries())

        def on_error(err: str) -> None:
            self.is_streaming = False
            self.error_message = err
            self.status_text = "Error"
            self.need_redraw = True

        self._stream_task = asyncio.create_task(
            stream_gateway_with_tools(
                self.config,
                self.messages,
                on_delta=on_delta,
                on_status=lambda s: setattr(self, "status_text", s) or self._mark_dirty(),
                on_done=on_done,
                on_error=on_error,
            )
        )

    def _launch_demo_for_prompt(self, prompt: str, push_stack: bool = False) -> None:
        low = prompt.lower().strip()
        if low.startswith("anime_detail:") or low == "anime_detail":
            aid = low.split(":", 1)[1] if ":" in low else "52991"
            prog = build_demo_anime_detail(aid)
            title = "Anime Detail View"
        elif low in ("back", "return"):
            if not self._pop_history():
                self._launch_demo_for_prompt("anime", push_stack=False)
            return
        elif low.startswith("math:") or any(tok in low for tok in ("solve", "x^", "= 0", "plot")):
            expr = low.split(":", 1)[1] if low.startswith("math:") else prompt
            if "x^" not in expr and "=" not in expr:
                expr = "x^3 - 6x^2 + 11x - 6 = 0"
            prog = build_demo_math_program(expr)
            title = f"Math: {expr[:30]}"
        elif low == "ops_diag":
            from ..demo import build_demo_ops_diagnostics
            prog = build_demo_ops_diagnostics()
            title = "Diagnostics Report"
        elif low == "ops_form":
            from ..demo import build_demo_ops_deploy_form
            prog = build_demo_ops_deploy_form()
            title = "Deploy Configuration"
        elif low.startswith("ops_deployed"):
            from ..demo import build_demo_ops_deployed
            prog = build_demo_ops_deployed(self.form_state)
            title = "Deployment Triggered"
        elif low.startswith("ops") or low.startswith("sys") or any(tok in low for tok in ("ops", "system", "cpu", "process", "metric", "service")):
            prog = build_demo_ops_program()
            title = "OpenUI · Service & System Control Center"
        elif low == "anime":
            prog = DEMO_ANIME_PROGRAM
            title = "Demo: Anime Explorer"
        else:
            prog = build_demo_ops_program()
            title = "OpenUI · Service & System Control Center"

        self._start_new_stream(title, push_stack=push_stack)
        self._stream_task = asyncio.create_task(
            stream_text_chunks(
                prog,
                on_delta=lambda ch: (self.stream_parser.push(ch, is_final=False), self._mark_dirty()),
                on_done=lambda: (
                    self.stream_parser.finish(),
                    setattr(self, "is_streaming", False),
                    setattr(self, "status_text", "Ready (Offline Demo)"),
                    self._mark_dirty(),
                ),
            )
        )

    async def _run_pending_queries(self) -> None:
        parsed = self.stream_parser._last_result
        if not parsed or not parsed.query_statements:
            return
        eval_res = evaluate_program(parsed, state_store=self.state_store, is_final=True)
        changed = False
        for q in parsed.query_statements:
            # Evaluate query tool & args
            tool_res = await execute_tool(
                str(q.ast.args[0].value if q.ast.args else ""),
                {},
            )
            self.query_cache[q.name] = tool_res
            changed = True
        if changed:
            self.need_redraw = True

    def _evaluate_and_render_doc(self, width: int) -> tuple[RenderedBlock, list[ModalSpec]]:
        parsed = self.stream_parser._last_result
        if parsed is None:
            return RenderedBlock(lines=[f"{FG_MUTED}Initializing...{RESET}"]), []

        eval_res = evaluate_program(
            parsed,
            state_store=self.state_store,
            query_resolver=lambda tname, args: self.query_cache.get(tname),
            mutation_states=self.mutation_states,
            is_final=not self.is_streaming,
        )
        self.state_store = eval_res.state

        # First pass to get current focusables so we know focused_id cleanly
        blk_probe, _ = render_document(
            eval_res,
            width=width,
            form_state=self.form_state,
            page_fields=self.page_fields,
            validation_errors=self.validation_errors,
            image_manager=self.image_manager,
            focused_id=None,
        )
        focs = blk_probe.focusables
        focused_id = focs[self.focus_idx % len(focs)].id if focs else None

        blk, _ = render_document(
            eval_res,
            width=width,
            form_state=self.form_state,
            page_fields=self.page_fields,
            validation_errors=self.validation_errors,
            image_manager=self.image_manager,
            focused_id=focused_id,
        )
        return blk, blk.modals

    def _render_ui(self) -> None:
        cols, rows = self.screen.get_size()
        panel_w = max(48, min(cols - 4, 102))
        panel_h = max(14, rows - 2)
        left_pad = max(0, (cols - panel_w) // 2)
        top_pad = max(0, (rows - panel_h) // 2)
        inner_w = panel_w - 6  # "│  " + inner_w + "  │"
        body_h = max(4, panel_h - 4)  # top border, status line, blank spacer, body..., bottom border

        self.active_modal = None
        if self.error_message:
            body_lines = [f"{FG_RED}{truncate_ansi(l, inner_w)}{RESET}" for l in self.error_message.splitlines()]
            self.focusables = []
            self.doc_images = []
        elif self.raw_mode:
            body_lines = [f"{FG_YELLOW}{truncate_ansi(l, inner_w)}{RESET}" for l in (self.stream_parser.buffer or "").splitlines()]
            self.focusables = []
            self.doc_images = []
        else:
            blk, modals = self._evaluate_and_render_doc(inner_w)
            body_lines = blk.lines
            self.focusables = blk.focusables
            self.doc_images = blk.images
            if modals:
                self.active_modal = modals[-1]

        if self.focusables:
            self.focus_idx = max(0, min(len(self.focusables) - 1, self.focus_idx))
        else:
            self.focus_idx = 0

        max_scroll = max(0, len(body_lines) - body_h)
        self.scroll_y = max(0, min(max_scroll, self.scroll_y))

        viewport_lines = body_lines[self.scroll_y : self.scroll_y + body_h]
        while len(viewport_lines) < body_h:
            viewport_lines.append("")

        # Build centered floating panel lines with solid dark background
        def _panel_row(content: str) -> str:
            padded = pad_ansi(truncate_ansi(content, inner_w), inner_w).replace(RESET, RESET + BG_DARK)
            margin = f"{BG_OUTER}{' ' * left_pad}" if left_pad else ""
            rmargin = " " * max(0, cols - left_pad - panel_w)
            return f"{margin}{BG_DARK}{FG_BORDER}│{RESET}{BG_DARK}  {FG_TEXT}{padded}  {FG_BORDER}│{RESET}{BG_OUTER}{rmargin}{RESET}"

        spin = _SPINNER[self.spinner_idx % len(_SPINNER)] if self.is_streaming else "✓"
        hist_tag = f"  {FG_ACCENT}[← {len(self.stack)}]{RESET}" if self.stack else ""
        title_str = f" {truncate_ansi(self.title, max(16, panel_w - 16))}{(' · raw' if self.raw_mode else '')} "
        side_l = max(2, (panel_w - 2 - visible_len(title_str)) // 2)
        side_r = max(2, panel_w - 2 - side_l - visible_len(title_str))
        margin_l = f"{BG_OUTER}{' ' * left_pad}" if left_pad else ""
        rmargin_str = " " * max(0, cols - left_pad - panel_w)
        top_border = (
            f"{margin_l}{BG_DARK}{FG_BORDER}╭{'─' * side_l}"
            f"{BOLD}{FG_HEADER}{title_str}{RESET}{BG_DARK}{FG_BORDER}{'─' * side_r}╮{RESET}{BG_OUTER}{rmargin_str}{RESET}"
        )

        status_left = f"{FG_YELLOW if self.is_streaming else FG_MUTED}{spin} {self.status_text}{RESET}{hist_tag}"
        toast_s = f"  {FG_GREEN}{self.toast_message}{RESET}" if self.toast_message else ""
        scroll_s = f"{FG_MUTED}[img:{self.image_manager.protocol}]  {int(round((self.scroll_y / max(1, max_scroll)) * 100)) if max_scroll else 100}%{RESET}"
        sgap = max(1, inner_w - visible_len(status_left + toast_s) - visible_len(scroll_s))
        status_row = _panel_row(f"{status_left}{toast_s}{' ' * sgap}{scroll_s}")
        spacer_row = _panel_row("")

        panel_lines = [top_border, status_row, spacer_row] + [_panel_row(l) for l in viewport_lines]

        # Bottom border with centered keyhints or inline `/` / `Input` prompt
        if self.bottom_mode is not None:
            prompt_prefix = "/" if self.bottom_mode == "prompt" else f"{self.bottom_label}: "
            ftext = f" {BOLD}{FG_YELLOW}{prompt_prefix}{RESET}{BG_DARK}{FG_TEXT}{self.bottom_buffer}█ "
            ftext = truncate_ansi(ftext, panel_w - 6)
        else:
            ftext = f" {FG_SUBTITLE}[Tab/j/k] Focus  [CR] Activate  [Backspace/u] Back  [/] Refine  [r] Raw  [q] Quit "
            ftext = truncate_ansi(ftext, panel_w - 6)
        f_l = max(2, (panel_w - 2 - visible_len(ftext)) // 2)
        f_r = max(2, panel_w - 2 - f_l - visible_len(ftext))
        bot_border = (
            f"{margin_l}{BG_DARK}{FG_BORDER}╰{'─' * f_l}{RESET}{BG_DARK}"
            f"{ftext.replace(RESET, RESET + BG_DARK)}{FG_BORDER}{'─' * f_r}╯{RESET}{BG_OUTER}{rmargin_str}{RESET}"
        )
        panel_lines.append(bot_border)

        blank_outer = f"{BG_OUTER}{' ' * cols}{RESET}"
        frame_lines = [blank_outer] * top_pad + panel_lines
        while len(frame_lines) < rows:
            frame_lines.append(blank_outer)

        # Convert visible ImageSlots to 1-based terminal screen coordinates
        body_screen_top = top_pad + 4  # 1-based: top_pad + top_border(1) + status(2) + spacer(3) -> body row 1 is top_pad+4
        body_screen_bot = top_pad + panel_h - 1  # bottom border row (exclusive for body)
        body_screen_left = left_pad + 4  # 1-based: left_pad + "│  "(3) -> content col 0 is left_pad+4

        placements: list[ImagePlacement] = []
        for im in self.doc_images:
            s_row = body_screen_top + (im.doc_row - self.scroll_y)
            s_col = body_screen_left + im.doc_col
            if s_row >= body_screen_top and (s_row + im.rows - 1) < body_screen_bot:
                placements.append(
                    ImagePlacement(
                        url=im.url,
                        screen_row=s_row,
                        screen_col=s_col,
                        cols=im.cols,
                        rows=im.rows,
                        image_id=self.image_manager.get_image_id(im.url),
                        alt=im.alt,
                    )
                )

        # Render Select Picker Overlay or Modal Overlay + Guardrail #1 occlusion filtering
        overlay_rect: tuple[int, int, int, int] | None = None
        if self.select_target is not None:
            opts = self.select_target.options or []
            ow = min(panel_w - 8, max(32, max([visible_len(o["label"]) for o in opts] or [16]) + 10))
            oh = min(body_h, len(opts) + 4)
            top = max(body_screen_top, (rows - oh) // 2)
            left = max(left_pad + 2, (cols - ow) // 2)
            overlay_rect = (top, left, top + oh - 1, left + ow - 1)
            box = [f"{BG_DARK}{FG_ACCENT}╭─ Select: {truncate_ansi(self.select_target.label, ow - 14)} {'─' * max(0, ow - 13 - len(self.select_target.label))}╮{RESET}"]
            for idx, opt in enumerate(opts[: oh - 2]):
                sel = idx == self.select_idx
                marker = "▸ " if sel else "  "
                txt = pad_ansi(truncate_ansi(marker + opt["label"], ow - 4), ow - 4)
                st = f"{BG_FOCUS}{BOLD}" if sel else f"{BG_DARK}{FG_TEXT}"
                box.append(f"{BG_DARK}{FG_ACCENT}│{RESET}{BG_DARK} {st}{txt}{RESET}{BG_DARK} {FG_ACCENT}│{RESET}")
            box.append(f"{BG_DARK}{FG_ACCENT}╰{'─' * (ow - 2)}╯{RESET}")
            for bi, bl in enumerate(box):
                r_idx = top - 1 + bi
                if 0 <= r_idx < len(frame_lines):
                    frame_lines[r_idx] = f"{BG_OUTER}{' ' * (left - 1)}{bl}{RESET}"

        elif self.active_modal is not None:
            mw = min(panel_w - 8, 70 if self.active_modal.size == "lg" else 56)
            mctx = RenderContext(
                width=mw - 4,
                state=self.state_store,
                form_state=self.form_state,
                page_fields=self.page_fields,
                validation_errors=self.validation_errors,
                image_manager=self.image_manager,
            )
            m_inner = RenderedBlock()
            for ch in self.active_modal.children:
                cb = render_node(ch, mctx, mw - 4)
                m_inner.lines.extend(cb.lines)
            mh = min(body_h, len(m_inner.lines) + 4)
            top = max(body_screen_top, (rows - mh) // 2)
            left = max(left_pad + 2, (cols - mw) // 2)
            overlay_rect = (top, left, top + mh - 1, left + mw - 1)
            m_lines = [f"{BG_DARK}{FG_ACCENT}╭─ {truncate_ansi(self.active_modal.title, mw - 6)} {'─' * max(0, mw - 5 - visible_len(self.active_modal.title))}╮{RESET}"]
            for ml in m_inner.lines[: mh - 2]:
                inner_ml = pad_ansi(truncate_ansi(ml, mw - 4), mw - 4).replace(RESET, RESET + BG_DARK)
                m_lines.append(f"{BG_DARK}{FG_ACCENT}│{RESET}{BG_DARK} {inner_ml} {FG_ACCENT}│{RESET}")
            m_lines.append(f"{BG_DARK}{FG_ACCENT}╰{'─' * (mw - 2)}╯{RESET}")
            for bi, bl in enumerate(m_lines):
                r_idx = top - 1 + bi
                if 0 <= r_idx < len(frame_lines):
                    frame_lines[r_idx] = f"{BG_OUTER}{' ' * (left - 1)}{bl}{RESET}"

        # Guardrail #1: Drop any Kitty/Sixel placement occluded by open modal/select overlay
        if overlay_rect is not None and placements:
            ot, ol, ob, oright = overlay_rect
            placements = [
                p
                for p in placements
                if (p.screen_row + p.rows - 1 < ot)
                or (p.screen_row > ob)
                or (p.screen_col + p.cols - 1 < ol)
                or (p.screen_col > oright)
            ]

        self.screen.render_frame(frame_lines, placements=placements, force_full=(overlay_rect is not None))

    def _ensure_focus_visible(self) -> None:
        if not self.focusables:
            return
        f = self.focusables[self.focus_idx]
        _, rows = self.screen.get_size()
        body_h = max(4, rows - 4)
        if f.doc_row < self.scroll_y:
            self.scroll_y = max(0, f.doc_row - 1)
        elif f.doc_row >= self.scroll_y + body_h:
            self.scroll_y = max(0, f.doc_row - body_h + 3)

    def _execute_action(self, foc: Focusable) -> None:
        act = foc.action
        steps = act.steps if isinstance(act, ActionValue) else [ActionStep(type="ToAssistant", message=foc.label)]
        for st in steps:
            if st.type == "Set" and st.target:
                self.state_store[st.target] = st.value
            elif st.type == "Reset" and st.targets:
                parsed = self.stream_parser._last_result
                if parsed:
                    ev = evaluate_program(parsed)
                    for tv in st.targets:
                        self.state_store[tv] = ev.state_defaults.get(tv)
                else:
                    for tv in st.targets:
                        self.state_store.pop(tv, None)
            elif st.type == "OpenUrl" and st.url:
                ok = open_url(st.url)
                self.toast_message = f"Opened {st.url[:30]}" if ok else f"URL: {st.url[:35]}"
            elif st.type == "Custom":
                if st.name == "CopyToClipboard":
                    txt = str(st.params.get("text") or (st.ordered_args[0] if st.ordered_args else ""))
                    ok = copy_to_clipboard(txt)
                    self.toast_message = "Copied to clipboard" if ok else f"Text: {txt[:30]}"
                elif st.name == "DrillDown":
                    title = str(st.params.get("title") or (st.ordered_args[0] if st.ordered_args else foc.label))
                    query = str(st.params.get("query") or (st.ordered_args[1] if len(st.ordered_args) > 1 else title))
                    item_id = st.ordered_args[2] if len(st.ordered_args) > 2 else (foc.drill_payload or {}).get("id")
                    if self.demo_mode:
                        self._launch_demo_for_prompt(query, push_stack=True)
                    else:
                        self.launch_prompt(f"Show detailed interactive dashboard for {title} (query={query}, id={item_id}). Fetch full details with tools first.", push_stack=True)
                    return
            elif st.type == "ToAssistant":
                if foc.form_name and foc.form_name in self.form_state:
                    self.validation_errors = {}
                    ok = True
                    for fname, entry in self.form_state[foc.form_name].items():
                        err = validate_field(entry.get("value"), entry.get("rules"))
                        if err:
                            self.validation_errors[fname] = err
                            ok = False
                    if not ok:
                        self.toast_message = "Fix validation errors"
                        return
                if self.demo_mode:
                    ctx_scene = st.context.get("scene") if isinstance(st.context, dict) else None
                    self._launch_demo_for_prompt(ctx_scene or st.message, push_stack=(st.message.lower() != "back"))
                    return
                payload = st.message
                if st.context is not None:
                    payload += f"\ncontext = {json.dumps(st.context)}"
                self.launch_prompt(payload, edit_mode=False, push_stack=True)
                return

    def _activate_focused(self) -> None:
        if not self.focusables:
            return
        f = self.focusables[self.focus_idx]
        if f.kind == "button":
            self._execute_action(f)
        elif f.kind == "tab" and f.state_key:
            val: Any = f.tab_value
            if f.state_key.startswith("__car_") and val is not None:
                val = int(val)
            self.state_store[f.state_key] = val
        elif f.kind == "accordion" and f.state_key:
            self.state_store[f.state_key] = not f.checked
        elif f.kind == "checkbox":
            new_v = not f.checked
            if f.binding_var:
                self.state_store[f.binding_var] = new_v
            if f.form_name:
                self.form_state.setdefault(f.form_name, {})[f.name] = {"value": new_v, "componentType": "checkbox", "rules": f.rules}
            else:
                self.page_fields[f.name] = {"value": new_v, "componentType": "checkbox", "rules": f.rules}
        elif f.kind == "checkbox_group_item" and f.binding_var:
            cur = dict(self.state_store.get(f.binding_var) or {})
            cur[f.item_name or f.label] = not f.checked
            self.state_store[f.binding_var] = cur
        elif f.kind == "radio":
            if f.binding_var:
                self.state_store[f.binding_var] = f.value
            if f.form_name:
                self.form_state.setdefault(f.form_name, {})[f.name] = {"value": f.value, "componentType": "radio", "rules": f.rules}
            else:
                self.page_fields[f.name] = {"value": f.value, "componentType": "radio", "rules": f.rules}
        elif f.kind == "chip":
            cur = self.page_fields.get(f.name, {}).get("value")
            if f.multi:
                s = list(cur) if isinstance(cur, list) else []
                if f.value in s:
                    s.remove(f.value)
                else:
                    s.append(f.value)
                new_v: Any = s
            else:
                new_v = f.value
            self.page_fields[f.name] = {"value": new_v, "componentType": "chips", "rules": f.rules}
        elif f.kind == "input":
            self.bottom_mode = "input"
            self.bottom_label = f.label or f.name
            self.bottom_buffer = "" if f.value is None else str(f.value)
            self.bottom_target = f
        elif f.kind == "select" and f.options:
            self.select_target = f
            self.select_idx = 0
            for idx, opt in enumerate(f.options):
                if str(opt["value"]) == str(f.value):
                    self.select_idx = idx
                    break

    def _handle_key(self, key: str) -> None:
        self.toast_message = None

        # 1. Bottom inline text entry (`/` refinement bar or `Input` field)
        if self.bottom_mode is not None:
            if key in ("ESC", "CTRL_C"):
                self.bottom_mode = None
                self.bottom_target = None
            elif key == "CR":
                val = self.bottom_buffer
                mode = self.bottom_mode
                target = self.bottom_target
                self.bottom_mode = None
                self.bottom_target = None
                if mode == "prompt":
                    if val.strip():
                        self.launch_prompt(val.strip(), edit_mode=True, push_stack=False)
                elif mode == "input" and target is not None:
                    if target.binding_var:
                        self.state_store[target.binding_var] = val
                    elif target.state_key:
                        self.state_store[target.state_key] = val
                    if target.form_name:
                        self.form_state.setdefault(target.form_name, {})[target.name] = {
                            "value": val,
                            "componentType": "input",
                            "rules": target.rules,
                        }
                    else:
                        self.page_fields[target.name] = {
                            "value": val,
                            "componentType": "input",
                            "rules": target.rules,
                        }
            elif key == "BS":
                self.bottom_buffer = self.bottom_buffer[:-1]
            elif len(key) == 1 and key.isprintable():
                self.bottom_buffer += key
            self.need_redraw = True
            return

        # 2. Select picker overlay
        if self.select_target is not None:
            opts = self.select_target.options or []
            if key in ("ESC", "q", "CTRL_C"):
                self.select_target = None
            elif key in ("j", "DOWN", "TAB"):
                self.select_idx = (self.select_idx + 1) % max(1, len(opts))
            elif key in ("k", "UP", "SHIFT_TAB"):
                self.select_idx = (self.select_idx - 1) % max(1, len(opts))
            elif key == "CR" and opts:
                choice = opts[self.select_idx]["value"]
                t = self.select_target
                if t.binding_var:
                    self.state_store[t.binding_var] = choice
                if t.form_name:
                    self.form_state.setdefault(t.form_name, {})[t.name] = {"value": choice, "componentType": "select", "rules": t.rules}
                else:
                    self.page_fields[t.name] = {"value": choice, "componentType": "select", "rules": t.rules}
                self.select_target = None
            self.need_redraw = True
            return

        # 3. Modal close on Esc/q
        if self.active_modal is not None and key in ("ESC", "q"):
            if self.active_modal.binding_var:
                self.state_store[self.active_modal.binding_var] = False
            self.need_redraw = True
            return

        # 4. Global Vim motions & actions
        if key in ("q", "CTRL_C"):
            self.running = False
            return
        if key == "ESC":
            if self.raw_mode:
                self.raw_mode = False
                self.need_redraw = True
            else:
                self.running = False
            return
        if key in ("BS", "u"):
            self._pop_history()
            return
        if key == "r":
            self.raw_mode = not self.raw_mode
            self.need_redraw = True
            return
        if key == "/":
            self.bottom_mode = "prompt"
            self.bottom_buffer = ""
            self.need_redraw = True
            return

        if key == "g":
            if self._last_g:
                self.scroll_y = 0
                self.focus_idx = 0
                self._last_g = False
            else:
                self._last_g = True
            self.need_redraw = True
            return
        self._last_g = False

        if key in ("G", "END"):
            self.scroll_y = 10**6
            if self.focusables:
                self.focus_idx = len(self.focusables) - 1
            self.need_redraw = True
            return
        if key == "HOME":
            self.scroll_y = 0
            self.focus_idx = 0
            self.need_redraw = True
            return
        if key in ("CTRL_D", "PGDN"):
            _, rows = self.screen.get_size()
            self.scroll_y += max(4, (rows - 4) // 2)
            self.need_redraw = True
            return
        if key in ("CTRL_U", "PGUP"):
            _, rows = self.screen.get_size()
            self.scroll_y = max(0, self.scroll_y - max(4, (rows - 4) // 2))
            self.need_redraw = True
            return

        if key in ("TAB", "j", "DOWN", "l", "RIGHT"):
            if key in ("l", "RIGHT") and self.focusables and self.focusables[self.focus_idx].kind == "slider":
                f = self.focusables[self.focus_idx]
                cur = float(f.value[0]) if isinstance(f.value, list) else float(f.value or f.min_val)
                nxt = min(f.max_val, cur + f.step)
                if f.binding_var:
                    self.state_store[f.binding_var] = [nxt]
            elif self.focusables:
                self.focus_idx = (self.focus_idx + 1) % len(self.focusables)
                self._ensure_focus_visible()
            else:
                self.scroll_y += 1
            self.need_redraw = True
            return

        if key in ("SHIFT_TAB", "k", "UP", "h", "LEFT"):
            if key in ("h", "LEFT") and self.focusables and self.focusables[self.focus_idx].kind == "slider":
                f = self.focusables[self.focus_idx]
                cur = float(f.value[0]) if isinstance(f.value, list) else float(f.value or f.min_val)
                nxt = max(f.min_val, cur - f.step)
                if f.binding_var:
                    self.state_store[f.binding_var] = [nxt]
            elif self.focusables:
                self.focus_idx = (self.focus_idx - 1) % len(self.focusables)
                self._ensure_focus_visible()
            else:
                self.scroll_y = max(0, self.scroll_y - 1)
            self.need_redraw = True
            return

        if key in ("CR", " "):
            self._activate_focused()
            self.need_redraw = True
            return

    async def run(self, initial_prompt: str) -> None:
        self.running = True
        self.screen.enter(on_resize=lambda _c, _r: self._mark_dirty())
        try:
            self.launch_prompt(initial_prompt, edit_mode=False, push_stack=False)
            tick = 0
            while self.running:
                if self.is_streaming and tick % 3 == 0:
                    self.spinner_idx += 1
                    self.need_redraw = True
                if self.need_redraw:
                    self._render_ui()
                    self.need_redraw = False
                key = self.screen.read_key_nonblocking(timeout=0.03)
                if key is not None:
                    self._handle_key(key)
                else:
                    await asyncio.sleep(0.015)
                tick += 1
        finally:
            self._cancel_stream()
            self.screen.exit()
