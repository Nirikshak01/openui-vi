"""viframe / openui-vi split-pane Vim-native Terminal OS for OpenUI Lang 1.0."""

from __future__ import annotations

import asyncio
import copy
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..config import AppConfig, save_user_config
from ..onboarding import run_tui_setup
from ..demo import (
    DEMO_ANIME_PROGRAM,
    build_demo_anime_detail,
    build_demo_math_program,
    build_demo_ops_deploy_form,
    build_demo_ops_deployed,
    build_demo_ops_diagnostics,
    build_demo_ops_program,
    register_demo_images,
    stream_text_chunks,
)
from ..gateway import stream_gateway_with_tools
from ..lang import StreamingParser, evaluate_program, merge_statements, parse_program, validate_field
from ..lang.evaluator import ActionStep, ActionValue
from ..prompt import build_system_prompt
from ..skills import get_registry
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
    apply_theme,
    pad_ansi,
    strip_ansi,
    truncate_ansi,
    visible_len,
    wrap_plain,
)
from .components import Focusable, ImageSlot, ModalSpec, RenderedBlock, RenderContext, render_document, render_node
from .image import ImageManager, ImagePlacement
from .palette import PALETTE_ITEMS, build_clean_chat_lines, build_palette_lines
from .refinement import build_local_refinement_patch, is_refinement_prompt
from .terminal import TerminalScreen
from .themes import BORDER_STYLE_NAMES, TEXT_STYLE_NAMES, THEME_NAMES
from .welcome import build_welcome_program, register_welcome_images

_SPINNER = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")

SPLASH_LOGO = (
    "▣ viframe",
    "Zero-Browser Vim-Native OpenUI Lang 1.0 Terminal OS",
)


@dataclass
class ChatEntry:
    role: str  # "user" | "assistant" | "system"
    text: str
    skill_name: str | None = None
    stage: str = ""
    traces: list[str] = field(default_factory=list)
    trace_collapsed: bool = False
    raw_data: Any = None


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
    raw_data: Any = None


class OpenUIViApp:
    """Split-pane Vim-native Terminal OS: Chat/Trace (left) + Live OpenUI Render (right)."""

    def __init__(self, config: AppConfig, demo_mode: str | None = None) -> None:
        self.config = config
        self.demo_mode = demo_mode
        self.running = False
        self.need_redraw = True
        self.raw_mode = False

        self.theme_name = config.theme
        self.border_style = config.border_style
        self.text_style = config.text_style
        apply_theme(self.theme_name, border_style=self.border_style, text_style=self.text_style)
        self.active_pane = "UI"  # "UI" | "CHAT"
        self.vim_mode = "NORMAL"  # "NORMAL" | "INSERT" | "COMMAND" | "SEARCH"

        self.image_manager = ImageManager(
            cache_dir=config.cache_dir,
            protocol=config.image_protocol,
            on_loaded=lambda _url: self._mark_dirty(),
        )
        if demo_mode:
            register_demo_images(self.image_manager)

        self.screen = TerminalScreen(image_manager=self.image_manager)
        self.skill_registry = get_registry()
        self.stack: list[ViewState] = []

        self.title = "viframe · OpenUI Lang 1.0"
        self.status_text = "Ready"
        self.is_streaming = False
        self.error_message: str | None = None
        self.toast_message: str | None = None
        self.spinner_idx = 0
        self.last_latency_ms = 0
        self._start_ts = time.monotonic()

        self.chat_log: list[ChatEntry] = []
        self.chat_scroll_y = 0
        self.chat_input = ""
        self.command_buffer = ""
        self.search_query = ""
        self.search_matches: list[int] = []
        self.search_match_idx = 0

        self.show_help = False
        self.show_inspector = False
        self.palette_open = False
        self.palette_idx = 0
        self.last_tool_data: Any = None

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

        # Inline field editor (when activating Input in UI pane)
        self.bottom_mode: str | None = None  # None | "input"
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

    @staticmethod
    def _stage_from_message(msg: str) -> str:
        low = msg.strip().lower()
        if low.startswith("scraping "):
            return low
        if any(k in low for k in ("fetching ", "querying ", "scraping ", "executing tool:")):
            # Extract concise source name
            src = low.split(":", 1)[-1].strip() if ":" in low else low
            for prefix in ("fetching ", "querying ", "scraping "):
                if src.startswith(prefix):
                    src = src[len(prefix) :]
            src = src.rstrip(".").split("(")[0].strip()
            return f"scraping {src[:28]}" if src else "scraping"
        if any(k in low for k in ("rendering", "parsing", "streaming openui")):
            return "rendering"
        if "thinking" in low:
            return "thinking"
        return ""

    def _add_trace(self, msg: str) -> None:
        if self.chat_log and self.chat_log[-1].role == "assistant":
            self.chat_log[-1].traces.append(msg)
            stage = self._stage_from_message(msg)
            if stage:
                self.chat_log[-1].stage = stage
        self.status_text = msg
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
                raw_data=self.last_tool_data,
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
        self.last_tool_data = prev.raw_data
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
        self._start_ts = time.monotonic()
        self.need_redraw = True

    def show_welcome(self, push_stack: bool = False) -> None:
        """Load the interactive split-pane welcome view with centered hero and live component gallery."""
        if push_stack and self.stream_parser.buffer.strip():
            self._push_history()
        self._cancel_stream()
        self.title = "Interactive Chat & OpenUI Studio"
        self.error_message = None
        self.status_text = "Ready (Chat)"
        register_welcome_images(self.image_manager)
        skills = self.skill_registry.list_skills()
        prog = build_welcome_program(skills)
        self.stream_parser = StreamingParser()
        self.stream_parser.push(prog, is_final=True)
        self.state_store = {}
        self.scroll_y = 0
        self.focus_idx = 0
        if not self.chat_log:
            self.chat_log.append(
                ChatEntry(
                    role="assistant",
                    skill_name="ready",
                    traces=[
                        f"{len(skills)} live skills ready ({', '.join(s.name for s in skills)})",
                        "OpenUI Lang 1.0 + Kitty/Sixel/Half-block renderer online",
                    ],
                    trace_collapsed=True,
                    text="Type a prompt below (`i`) or press `Ctrl+P` for commands.",
                )
            )
        self.need_redraw = True

    def _ensure_system_message(self) -> None:
        sys_msg = {"role": "system", "content": build_system_prompt(edit_mode=False)}
        if not self.messages:
            self.messages = [sys_msg]
        elif self.messages[0].get("role") != "system":
            self.messages.insert(0, sys_msg)

    def _record_skill_turn(self, user_prompt: str, skill_name: str, data: dict[str, Any], program: str) -> None:
        self._ensure_system_message()
        if not self.messages or self.messages[-1].get("role") != "user" or self.messages[-1].get("content") != user_prompt:
            self.messages.append({"role": "user", "content": user_prompt})
        compact_data = json.dumps(data, ensure_ascii=False, default=str)[:2500]
        self.messages.append(
            {
                "role": "assistant",
                "content": f"[Skill `{skill_name}` data: {compact_data}]\n\n{program}",
            }
        )

    def _launch_skill_detail(
        self,
        skill: Any,
        *,
        item_id: str,
        title: str,
        source: str,
        push_stack: bool = True,
    ) -> None:
        prompt_label = f"Details: {title}"
        self.chat_log.append(ChatEntry(role="user", text=prompt_label))
        self.chat_log.append(ChatEntry(role="assistant", skill_name=skill.name, text="", stage="loading details", traces=[f"Local drill-down -> {skill.name}.detail({item_id})"], trace_collapsed=True))
        self._start_new_stream(f"{skill.name} · {truncate_ansi(title, 32)}", push_stack=push_stack)

        async def _run_detail() -> None:
            try:
                data = await skill.detail(item_id=item_id, title=title, source=source, trace=self._add_trace)
                self.last_tool_data = data
                program = skill.render_detail(data)
                summary = f"Loaded details for {title}."
                self._record_skill_turn(prompt_label, skill.name, data, program)
                if self.chat_log and self.chat_log[-1].role == "assistant":
                    self.chat_log[-1].raw_data = data
                    self.chat_log[-1].text = summary
                    self.chat_log[-1].stage = ""

                def _on_done() -> None:
                    self.stream_parser.finish()
                    self.is_streaming = False
                    self.last_latency_ms = int((time.monotonic() - self._start_ts) * 1000)
                    self.status_text = f"Detail ({skill.name})"
                    self._mark_dirty()

                await stream_text_chunks(
                    program,
                    on_delta=lambda ch: (self.stream_parser.push(ch, is_final=False), self._mark_dirty()),
                    on_done=_on_done,
                    chunk_size=64,
                    interval=0.008,
                )
            except asyncio.CancelledError:
                return
            except Exception as exc:
                self.is_streaming = False
                self.error_message = f"Detail `{skill.name}` error: {exc}"
                self.status_text = "Error"
                self._mark_dirty()

        self._stream_task = asyncio.create_task(_run_detail())

    def launch_prompt(self, user_prompt: str, edit_mode: bool = False, push_stack: bool = False) -> None:
        """Route user prompt: LLM with skill tools when key is set; skill templates as offline fallback."""
        if not edit_mode and user_prompt not in ("ops_diag", "ops_form") and not user_prompt.startswith(("ops_deployed", "anime_detail")):
            self.chat_log.append(ChatEntry(role="user", text=user_prompt))
            self.chat_log.append(ChatEntry(role="assistant", text="", stage="thinking", traces=["Routing request..."], trace_collapsed=True))

        if self.demo_mode:
            self._launch_demo_for_prompt(user_prompt, push_stack=push_stack)
            return

        has_key = bool(self.config.get_api_key())

        # 1. Offline / No-Key Fallback: deterministic auto-discovered Skills
        matched_skill = None if (edit_mode or has_key) else self.skill_registry.match(user_prompt)
        if matched_skill is not None:
            self._start_new_stream(f"{matched_skill.name} · {truncate_ansi(user_prompt, 32)}", push_stack=push_stack)
            if self.chat_log and self.chat_log[-1].role == "assistant":
                self.chat_log[-1].skill_name = matched_skill.name
                self.chat_log[-1].traces = [f"Offline / No-Key Fallback -> `{matched_skill.name}` template"]

            async def _run_skill() -> None:
                try:
                    self._add_trace("thinking")
                    data = await matched_skill.fetch(user_prompt, trace=self._add_trace)
                    self.last_tool_data = data
                    self._add_trace("thinking")
                    program = matched_skill.render(data)
                    self._add_trace("rendering")
                    summary = ""
                    if hasattr(matched_skill, "summarize"):
                        summary = str(matched_skill.summarize(data) or "")
                    if not summary:
                        summary = str(data.get("summary") or f"Offline template `{matched_skill.name}` ({data.get('source', 'live')}).")
                    self._record_skill_turn(user_prompt, matched_skill.name, data, program)
                    if self.chat_log and self.chat_log[-1].role == "assistant":
                        self.chat_log[-1].raw_data = data
                        self.chat_log[-1].text = ""

                    total_len = max(1, len(program))
                    streamed_chars = 0

                    def _on_skill_delta(ch: str) -> None:
                        nonlocal streamed_chars
                        streamed_chars += len(ch)
                        self.stream_parser.push(ch, is_final=False)
                        if self.chat_log and self.chat_log[-1].role == "assistant":
                            cut = min(len(summary), max(1, int(len(summary) * (streamed_chars / total_len))))
                            self.chat_log[-1].text = summary[:cut]
                        self._mark_dirty()

                    def _on_skill_done() -> None:
                        self.stream_parser.finish()
                        if self.chat_log and self.chat_log[-1].role == "assistant":
                            self.chat_log[-1].text = summary
                            self.chat_log[-1].stage = ""
                        self.is_streaming = False
                        self.last_latency_ms = int((time.monotonic() - self._start_ts) * 1000)
                        self.status_text = f"Offline ({matched_skill.name})"
                        self._mark_dirty()

                    await stream_text_chunks(
                        program,
                        on_delta=_on_skill_delta,
                        on_done=_on_skill_done,
                        chunk_size=64,
                        interval=0.008,
                    )
                except asyncio.CancelledError:
                    return
                except Exception as exc:
                    self.is_streaming = False
                    self.error_message = f"Skill `{matched_skill.name}` error: {exc}"
                    self.status_text = "Error"
                    if self.chat_log and self.chat_log[-1].role == "assistant":
                        self.chat_log[-1].stage = ""
                        self.chat_log[-1].text = f"Skill `{matched_skill.name}` failed."
                    self._mark_dirty()

            self._stream_task = asyncio.create_task(_run_skill())
            return

        # 2. Edit-mode incremental patching via local editMode or Gateway
        if edit_mode and self.stream_parser.buffer.strip():
            if push_stack:
                self._push_history()
            local_patch = build_local_refinement_patch(self.stream_parser.buffer, user_prompt)
            if local_patch is not None:
                self._cancel_stream()
                merged = merge_statements(self.stream_parser.buffer, local_patch)
                self.stream_parser = StreamingParser()
                self.stream_parser.push(merged, is_final=True)
                self.scroll_y = 0
                self.focus_idx = 0
                self.is_streaming = False
                self.status_text = "Patched"
                if self.chat_log and self.chat_log[-1].role == "assistant":
                    self.chat_log[-1].stage = ""
                    self.chat_log[-1].traces.append("Applied editMode merge_statements patch")
                    self.chat_log[-1].text = f"Refined active view ({user_prompt})."
                self.need_redraw = True
                return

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
                self.last_latency_ms = int((time.monotonic() - self._start_ts) * 1000)
                self.status_text = "Patched"
                if self.chat_log and self.chat_log[-1].role == "assistant":
                    self.chat_log[-1].text = "Applied incremental editMode patch."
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
                    on_status=self._add_trace,
                    on_done=on_done,
                    on_error=on_error,
                )
            )
            return

        # 3. Full OpenUI Gateway + tool-calling loop (preserves conversation history)
        self._start_new_stream(truncate_ansi(user_prompt, 42), push_stack=push_stack)
        self._add_trace("Thinking / Running tools...")
        self._ensure_system_message()
        self.messages.append({"role": "user", "content": user_prompt})

        def on_delta(d: str) -> None:
            self.stream_parser.push(d, is_final=False)
            if self.chat_log and self.chat_log[-1].role == "assistant":
                self.chat_log[-1].stage = "rendering"
                if not self.chat_log[-1].text:
                    self.chat_log[-1].text = "Streaming OpenUI Lang UI to right pane..."
            self.need_redraw = True

        def on_done(full: str) -> None:
            self.stream_parser.finish()
            self.messages.append({"role": "assistant", "content": full})
            self.is_streaming = False
            self.last_latency_ms = int((time.monotonic() - self._start_ts) * 1000)
            self.status_text = "Ready"
            if self.chat_log and self.chat_log[-1].role == "assistant":
                self.chat_log[-1].stage = ""
                self.chat_log[-1].text = "Streamed OpenUI Lang UI to right pane."
            self.need_redraw = True
            asyncio.create_task(self._run_pending_queries())

        def on_error(err: str) -> None:
            self.is_streaming = False
            self.error_message = err
            self.status_text = "Error"
            if self.chat_log and self.chat_log[-1].role == "assistant":
                self.chat_log[-1].stage = ""
                self.chat_log[-1].text = f"Error: {err.splitlines()[0]}"
            self.need_redraw = True

        self._stream_task = asyncio.create_task(
            stream_gateway_with_tools(
                self.config,
                self.messages,
                on_delta=on_delta,
                on_status=self._add_trace,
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
                self._launch_demo_for_prompt("ops", push_stack=False)
            return
        elif low.startswith("math:") or any(tok in low for tok in ("solve", "x^", "= 0", "plot")):
            expr = low.split(":", 1)[1] if low.startswith("math:") else prompt
            if "x^" not in expr and "=" not in expr:
                expr = "x^3 - 6x^2 + 11x - 6 = 0"
            prog = build_demo_math_program(expr)
            title = f"Math: {expr[:30]}"
        elif low == "ops_diag":
            prog = build_demo_ops_diagnostics()
            title = "Diagnostics Report"
        elif low == "ops_form":
            prog = build_demo_ops_deploy_form()
            title = "Deploy Configuration"
        elif low.startswith("ops_deployed"):
            prog = build_demo_ops_deployed(self.form_state)
            title = "Deployment Triggered"
        elif low == "anime":
            prog = DEMO_ANIME_PROGRAM
            title = "Demo: Anime Explorer"
        else:
            prog = build_demo_ops_program()
            title = "viframe · Service & System Control Center"

        self._start_new_stream(title, push_stack=push_stack)
        if self.chat_log and self.chat_log[-1].role == "assistant":
            self.chat_log[-1].traces = ["Loaded offline simulator", "Parsing OpenUI Lang 1.0..."]
            self.chat_log[-1].text = f"Rendered `{title}`."

        self._stream_task = asyncio.create_task(
            stream_text_chunks(
                prog,
                on_delta=lambda ch: (self.stream_parser.push(ch, is_final=False), self._mark_dirty()),
                on_done=lambda: (
                    self.stream_parser.finish(),
                    setattr(self, "is_streaming", False),
                    setattr(self, "last_latency_ms", int((time.monotonic() - self._start_ts) * 1000)),
                    setattr(self, "status_text", "Ready (Offline Demo)"),
                    self._mark_dirty(),
                ),
            )
        )

    async def _run_pending_queries(self) -> None:
        parsed = self.stream_parser._last_result
        if not parsed or not parsed.query_statements:
            return
        changed = False
        for q in parsed.query_statements:
            tool_res = await execute_tool(
                str(q.ast.args[0].value if q.ast.args else ""),
                {},
            )
            self.query_cache[q.name] = tool_res
            self.last_tool_data = tool_res
            changed = True
        if changed:
            self.need_redraw = True

    def _evaluate_and_render_doc(self, width: int) -> tuple[RenderedBlock, list[ModalSpec]]:
        parsed = self.stream_parser._last_result
        if parsed is None:
            return (
                RenderedBlock(
                    lines=[
                        f"{BOLD}{FG_HEADER}{SPLASH_LOGO[0]}{RESET}",
                        f"{FG_MUTED}{SPLASH_LOGO[1]}{RESET}",
                        "",
                        f"{FG_SUBTITLE}Press `i` to type in chat, `:` for commands, `?` for help.{RESET}",
                    ]
                ),
                [],
            )

        eval_res = evaluate_program(
            parsed,
            state_store=self.state_store,
            query_resolver=lambda tname, args: self.query_cache.get(tname),
            mutation_states=self.mutation_states,
            is_final=not self.is_streaming,
        )
        self.state_store = eval_res.state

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
        focused_id = focs[self.focus_idx % len(focs)].id if (focs and self.active_pane == "UI") else None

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

    def _build_chat_lines(self, width: int) -> list[str]:
        return build_clean_chat_lines(
            self.chat_log,
            width,
            model_name=self.config.model,
            skill_count=len(self.skill_registry.skills),
            has_key=bool(self.config.get_api_key()),
            is_streaming=self.is_streaming,
            spinner_idx=self.spinner_idx,
            search_query=self.search_query,
        )

    def _render_ui(self) -> None:
        cols, rows = self.screen.get_size()
        split_mode = cols >= 84

        if split_mode:
            left_w = max(30, min(46, int(cols * 0.35)))
            right_w = cols - left_w - 1  # 1 col divider
        else:
            left_w = cols
            right_w = cols

        body_h = max(4, rows - 3)  # top header, pane header, bottom status line
        right_inner_w = max(24, right_w - 4)
        left_inner_w = max(20, left_w - 3)

        # Build Right Pane (OpenUI Render or Source Inspector / Raw)
        self.active_modal = None
        if self.error_message:
            err_title = "Request Error"
            err_body = self.error_message.strip()
            err_prog = f'root = Card([Callout("error", {json.dumps(err_title)}, {json.dumps(err_body)})])'
            err_ev = evaluate_program(parse_program(err_prog))
            blk, _ = render_document(
                err_ev,
                width=right_inner_w,
                form_state={},
                page_fields={},
                validation_errors={},
                image_manager=self.image_manager,
            )
            right_lines = blk.lines
            self.focusables = []
            self.doc_images = []
        elif self.raw_mode:
            right_lines = [f"{FG_YELLOW}{truncate_ansi(l, right_inner_w)}{RESET}" for l in (self.stream_parser.buffer or "").splitlines()]
            self.focusables = []
            self.doc_images = []
        else:
            blk, modals = self._evaluate_and_render_doc(right_inner_w)
            right_lines = blk.lines
            self.focusables = blk.focusables
            self.doc_images = blk.images
            if modals:
                self.active_modal = modals[-1]

        if self.focusables:
            self.focus_idx = max(0, min(len(self.focusables) - 1, self.focus_idx))
        else:
            self.focus_idx = 0

        max_scroll = max(0, len(right_lines) - body_h)
        self.scroll_y = max(0, min(max_scroll, self.scroll_y))
        right_view = right_lines[self.scroll_y : self.scroll_y + body_h]
        while len(right_view) < body_h:
            right_view.append("")

        # Build Left Pane (Chat + Collapsible Trace + Inline Prompt Box)
        chat_body_h = max(1, body_h - 2) if body_h >= 3 else body_h
        chat_lines = self._build_chat_lines(left_inner_w)
        max_chat_scroll = max(0, len(chat_lines) - chat_body_h)
        if self.is_streaming:
            self.chat_scroll_y = max_chat_scroll
        self.chat_scroll_y = max(0, min(max_chat_scroll, self.chat_scroll_y))
        chat_view = chat_lines[self.chat_scroll_y : self.chat_scroll_y + chat_body_h]
        while len(chat_view) < chat_body_h:
            chat_view.append("")
        if body_h >= 3:
            prompt_rule = f"{FG_BORDER}{'─' * left_inner_w}{RESET}"
            if self.vim_mode == "INSERT":
                max_inp = max(6, left_inner_w - 4)
                vis_inp = self.chat_input[-max_inp:] if len(self.chat_input) > max_inp else self.chat_input
                prompt_box = f"{FG_ACCENT}❯ {RESET}{BOLD}{FG_TEXT}{vis_inp}█{RESET}"
            else:
                prompt_box = f"{FG_MUTED}❯ type what you want (i to type){RESET}"
            chat_view.extend([prompt_rule, prompt_box])

        # Top global bar
        spin = _SPINNER[self.spinner_idx % len(_SPINNER)] if self.is_streaming else "✓"
        hist_tag = f"  {FG_ACCENT}[← {len(self.stack)}]{RESET}" if self.stack else ""
        top_left = f" {BOLD}{FG_HEADER}{SPLASH_LOGO[0]}{RESET} {FG_BORDER}│{RESET} {FG_TEXT}{truncate_ansi(self.title, max(16, cols - 48))}{RESET}{hist_tag}"
        top_right = f"{FG_YELLOW if self.is_streaming else FG_GREEN}{spin} {self.status_text}{RESET}  {FG_MUTED}[img:{self.image_manager.protocol}] {self.last_latency_ms}ms{RESET} "
        tgap = max(1, cols - visible_len(top_left) - visible_len(top_right))
        top_bar = f"{BG_SURFACE}{(top_left + (' ' * tgap) + top_right).replace(RESET, RESET + BG_SURFACE)}{RESET}"

        # Pane subheaders
        chat_hdr_col = f"{BOLD}{FG_ACCENT}" if self.active_pane == "CHAT" else FG_MUTED
        ui_hdr_col = f"{BOLD}{FG_ACCENT}" if self.active_pane == "UI" else FG_MUTED
        if split_mode:
            lh = pad_ansi(f" {chat_hdr_col}CHAT{RESET} {FG_MUTED}· {self.theme_name}{RESET}", left_w).replace(RESET, RESET + BG_DARK)
            rh = pad_ansi(f"  {ui_hdr_col}OPENUI RENDER{RESET} {FG_MUTED}({len(self.focusables)} widgets){RESET}", right_w).replace(RESET, RESET + BG_DARK)
            pane_bar = f"{BG_DARK}{lh}{FG_BORDER}│{BG_DARK}{rh}{RESET}"
        else:
            lbl = "CHAT" if self.active_pane == "CHAT" else "OPENUI RENDER"
            pane_bar = f"{BG_DARK}{pad_ansi(f' {BOLD}{FG_ACCENT}{lbl}{RESET}', cols).replace(RESET, RESET + BG_DARK)}{RESET}"

        # Assemble body rows
        frame_lines: list[str] = [top_bar, pane_bar]
        for r in range(body_h):
            if split_mode:
                lcell = pad_ansi(truncate_ansi(" " + chat_view[r], left_w), left_w).replace(RESET, RESET + BG_DARK)
                rcell = pad_ansi(truncate_ansi("  " + right_view[r], right_w), right_w).replace(RESET, RESET + BG_DARK)
                frame_lines.append(f"{BG_DARK}{lcell}{FG_BORDER}│{RESET}{BG_DARK}{rcell}{RESET}")
            else:
                src_line = chat_view[r] if self.active_pane == "CHAT" else right_view[r]
                cell = pad_ansi(truncate_ansi("  " + src_line, cols), cols).replace(RESET, RESET + BG_DARK)
                frame_lines.append(f"{BG_DARK}{cell}{RESET}")

        # Calculate exact 1-based screen coordinates for Kitty/Sixel placements in Right Pane
        body_screen_top = 3  # 1-based row after top_bar(1) and pane_bar(2)
        body_screen_bot = rows  # bottom status bar is row `rows`
        body_screen_left = (left_w + 4) if split_mode else 3  # 1-based col after divider + 2 spaces

        placements: list[ImagePlacement] = []
        if split_mode or self.active_pane == "UI":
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

        # Overlays: Which-key Help (`?`), Source Inspector (`e`), Select Picker, or Modal
        overlay_rect: tuple[int, int, int, int] | None = None

        def _draw_overlay(title: str, content_lines: list[str], w_target: int) -> None:
            nonlocal overlay_rect
            ow = min(cols - 4, w_target)
            oh = min(body_h, len(content_lines) + 2)
            top = max(3, (rows - oh) // 2)
            left = max(2, (cols - ow) // 2)
            overlay_rect = (top, left, top + oh - 1, left + ow - 1)
            tstr = truncate_ansi(title, ow - 6)
            box = [f"{BG_DARK}{FG_ACCENT}╭─ {tstr} {'─' * max(0, ow - 5 - visible_len(tstr))}╮{RESET}"]
            for cl in content_lines[: oh - 2]:
                inner_cl = pad_ansi(truncate_ansi(cl, ow - 4), ow - 4).replace(RESET, RESET + BG_DARK)
                box.append(f"{BG_DARK}{FG_ACCENT}│{RESET}{BG_DARK} {inner_cl} {FG_ACCENT}│{RESET}")
            box.append(f"{BG_DARK}{FG_ACCENT}╰{'─' * (ow - 2)}╯{RESET}")
            for bi, bl in enumerate(box):
                r_idx = top - 1 + bi
                if 0 <= r_idx < len(frame_lines):
                    frame_lines[r_idx] = f"{BG_OUTER}{' ' * (left - 1)}{bl}{RESET}"

        if self.palette_open:
            pw = min(cols - 4, 62)
            _draw_overlay("Command Palette (Ctrl+P / Alt+Space)", build_palette_lines(self.palette_idx, pw), pw)
        elif self.show_help:
            help_lines = [
                f"{BOLD}{FG_HEADER}Navigation & Modes{RESET}",
                "  <Tab>      Switch pane (CHAT <-> UI)      i / a     Enter INSERT chat mode",
                "  j / k      Scroll active pane             w / b     Move widget focus",
                "  gg / G     Jump top / bottom              :         COMMAND (:components :skills :open)",
                "  Ctrl-d/u   Half-page scroll               /         SEARCH in pane (n / N next/prev)",
                "  <CR>       Activate / drill down          <Space>   Toggle TodoList / Checkbox",
                "  t          Toggle trace steps in chat     e         Expand OpenUI Lang + JSON inspector",
                "  r          Toggle raw OpenUI Lang         Bksp / u  Pop history / undo refinement",
                "  ? / q      Close overlay / Quit",
            ]
            _draw_overlay("viframe · Which-Key Help", help_lines, 84)
        elif self.show_inspector:
            insp = [f"{BOLD}{FG_HEADER}OpenUI Lang Source:{RESET}"]
            for sl in (self.stream_parser.buffer or "(empty)").splitlines()[:12]:
                insp.append(f"{FG_YELLOW}{sl}{RESET}")
            if self.last_tool_data is not None:
                insp.append("")
                insp.append(f"{BOLD}{FG_HEADER}Tool / Skill Payload:{RESET}")
                for jl in json.dumps(self.last_tool_data, indent=2)[:1200].splitlines()[:12]:
                    insp.append(f"{FG_CYAN}{jl}{RESET}")
            insp.append("")
            insp.append(f"{FG_MUTED}Press q or <Esc> to collapse{RESET}")
            _draw_overlay("Source & Data Inspector (e)", insp, 84)
        elif self.select_target is not None:
            opts = self.select_target.options or []
            s_lines = []
            for idx, opt in enumerate(opts):
                sel = idx == self.select_idx
                st = f"{BG_FOCUS}{BOLD}" if sel else f"{BG_DARK}{FG_TEXT}"
                s_lines.append(f"{st}{('▸ ' if sel else '  ')}{opt['label']}{RESET}")
            _draw_overlay(f"Select: {self.select_target.label}", s_lines, 48)
        elif self.active_modal is not None:
            mw = min(cols - 6, 68 if self.active_modal.size == "lg" else 54)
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
                m_inner.lines.extend(render_node(ch, mctx, mw - 4).lines)
            _draw_overlay(self.active_modal.title, m_inner.lines, mw)

        if overlay_rect is not None and placements:
            placements = []

        # Bottom Vim status & input bar
        if self.bottom_mode == "input":
            bar = f" {BOLD}{FG_YELLOW}{self.bottom_label}: {RESET}{FG_TEXT}{self.bottom_buffer}█"
            status_line = f"{BG_SURFACE}{pad_ansi(truncate_ansi(bar, cols), cols).replace(RESET, RESET + BG_SURFACE)}{RESET}"
        elif self.vim_mode == "INSERT":
            bar = f" {BG_PRIMARY}{BOLD} INSERT {RESET} {FG_ACCENT}❯ {RESET}{FG_TEXT}{self.chat_input}█  {FG_MUTED}(<CR> send · <Esc> normal · <Tab> UI pane){RESET}"
            status_line = f"{BG_SURFACE}{pad_ansi(truncate_ansi(bar, cols), cols).replace(RESET, RESET + BG_SURFACE)}{RESET}"
        elif self.vim_mode == "COMMAND":
            bar = f" {BG_PRIMARY}{BOLD} COMMAND {RESET} {FG_YELLOW}:{self.command_buffer}█{RESET}"
            status_line = f"{BG_SURFACE}{pad_ansi(truncate_ansi(bar, cols), cols).replace(RESET, RESET + BG_SURFACE)}{RESET}"
        elif self.vim_mode == "SEARCH":
            bar = f" {BG_PRIMARY}{BOLD} SEARCH {RESET} {FG_CYAN}/{self.search_query}█{RESET}"
            status_line = f"{BG_SURFACE}{pad_ansi(truncate_ansi(bar, cols), cols).replace(RESET, RESET + BG_SURFACE)}{RESET}"
        else:
            mode_pill = f" {BG_PRIMARY}{BOLD} {self.vim_mode} {RESET}"
            pane_pill = f" {FG_ACCENT}[{self.active_pane}]{RESET}"
            toast = f"  {FG_GREEN}{self.toast_message}{RESET}" if self.toast_message else ""
            hints = f"  {FG_MUTED}[i] Chat  [Ctrl+P] Palette  [Tab] Pane  [CR] Open  [t] Trace  [:] Cmd  [?] Help  [q] Quit{RESET}"
            pct = f" {FG_CYAN}{int(round((self.scroll_y / max(1, max_scroll)) * 100)) if max_scroll else 100}%{RESET} "
            left_b = truncate_ansi(mode_pill + pane_pill + toast + hints, max(12, cols - visible_len(pct) - 1))
            gap_b = max(1, cols - visible_len(left_b) - visible_len(pct))
            status_line = f"{BG_SURFACE}{(left_b + (' ' * gap_b) + pct).replace(RESET, RESET + BG_SURFACE)}{RESET}"

        frame_lines.append(status_line)
        self.screen.render_frame(frame_lines, placements=placements, force_full=(overlay_rect is not None))

    def _ensure_focus_visible(self) -> None:
        if not self.focusables:
            return
        f = self.focusables[self.focus_idx]
        _, rows = self.screen.get_size()
        body_h = max(4, rows - 3)
        if f.doc_row < self.scroll_y:
            self.scroll_y = max(0, f.doc_row - 1)
        elif f.doc_row >= self.scroll_y + body_h:
            self.scroll_y = max(0, f.doc_row - body_h + 3)

    def _run_command(self, raw_cmd: str) -> None:
        cmd = raw_cmd.strip().lstrip(":")
        if not cmd:
            return
        parts = cmd.split(None, 1)
        head = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""

        if head in ("q", "quit", "exit"):
            self.running = False
        elif head == "help":
            self.show_help = True
        elif head == "skills":
            skills = self.skill_registry.list_skills()
            rows_json = json.dumps(
                [{"name": s.name, "desc": s.description, "triggers": ", ".join(s.triggers[:4])} for s in skills]
            )
            prog = f"""root = Card([hdr, tbl])
hdr = CardHeader("Auto-Discovered Skills ({len(skills)})", "Add any .py file in openui_vi/skills/ to register a new skill")
sk = {rows_json}
tbl = Table([Col("Skill", sk.name), Col("Triggers", sk.triggers), Col("Description", sk.desc)])"""
            self._start_new_stream("Skills Registry", push_stack=True)
            self.stream_parser.push(prog, is_final=True)
            self.is_streaming = False
            self.status_text = f"{len(skills)} skills loaded"
        elif head == "theme":
            if arg and arg in THEME_NAMES:
                self.theme_name = arg
            elif not arg:
                idx = THEME_NAMES.index(self.theme_name) if self.theme_name in THEME_NAMES else 0
                self.theme_name = THEME_NAMES[(idx + 1) % len(THEME_NAMES)]
            else:
                self.toast_message = f"Themes: {', '.join(THEME_NAMES)}"
                return
            apply_theme(self.theme_name, border_style=self.border_style, text_style=self.text_style)
            save_user_config({"theme": self.theme_name})
            self.toast_message = f"Theme: {self.theme_name}"
        elif head == "border":
            if arg and arg in BORDER_STYLE_NAMES:
                self.border_style = arg
            elif not arg:
                self.border_style = "sharp" if self.border_style == "rounded" else "rounded"
            else:
                self.toast_message = f"Borders: {', '.join(BORDER_STYLE_NAMES)}"
                return
            apply_theme(self.theme_name, border_style=self.border_style, text_style=self.text_style)
            save_user_config({"border_style": self.border_style})
            self.toast_message = f"Border: {self.border_style}"
        elif head in ("style", "appearance"):
            if arg and arg in TEXT_STYLE_NAMES:
                self.text_style = arg
            elif not arg:
                idx = TEXT_STYLE_NAMES.index(self.text_style) if self.text_style in TEXT_STYLE_NAMES else 0
                self.text_style = TEXT_STYLE_NAMES[(idx + 1) % len(TEXT_STYLE_NAMES)]
            else:
                self.toast_message = f"Styles: {', '.join(TEXT_STYLE_NAMES)}"
                return
            apply_theme(self.theme_name, border_style=self.border_style, text_style=self.text_style)
            save_user_config({"text_style": self.text_style})
            self.toast_message = f"Text style: {self.text_style}"
        elif head == "config":
            key_src = self.config.get_api_key_source()
            has_key = f"configured ({key_src})" if self.config.get_api_key() else f"not set ({key_src})"
            rows_json = json.dumps(
                [
                    {"setting": "Profile Name", "value": self.config.profile_name},
                    {"setting": "Base URL", "value": self.config.base_url},
                    {"setting": "Model", "value": self.config.model},
                    {"setting": "API Key", "value": has_key},
                    {"setting": "Theme", "value": self.theme_name},
                    {"setting": "Border Style", "value": self.border_style},
                    {"setting": "Text Style", "value": self.text_style},
                ]
            )
            prog = f"""root = Card([hdr, tbl, tip])
hdr = CardHeader("viframe Configuration", "Run `viframe --setup` or use :theme / :border / :style")
cfg = {rows_json}
tbl = Table([Col("Setting", cfg.setting), Col("Value", cfg.value)])
tip = Callout("info", "Env Overrides", "export OPENUI_API_KEY / THESYS_API_KEY, OPENUI_BASE_URL, OPENUI_MODEL")"""
            self._start_new_stream("Configuration", push_stack=True)
            self.stream_parser.push(prog, is_final=True)
            self.is_streaming = False
            self.status_text = "config"
        elif head == "setup":
            if self.screen._entered:
                self.screen.exit()
                new_cfg = run_tui_setup(self.config)
                self.screen.enter()
            else:
                new_cfg = run_tui_setup(self.config)
            self.config = new_cfg
            self.theme_name = new_cfg.theme
            self.border_style = new_cfg.border_style
            self.text_style = new_cfg.text_style
            apply_theme(self.theme_name, border_style=self.border_style, text_style=self.text_style)
            self.need_redraw = True
            self.toast_message = f"Updated: {self.theme_name} · {self.border_style} · {self.text_style}"
        elif head == "open" and arg:
            self.launch_prompt(arg if arg.startswith("http") else f"https://{arg}", push_stack=True)
        elif head == "export":
            out_path = Path(arg or "viframe-export.oui")
            out_path.write_text(self.stream_parser.buffer or "", encoding="utf-8")
            self.toast_message = f"Exported to {out_path}"
        elif head == "demo":
            self.demo_mode = arg if arg in ("ops", "anime", "math") else "ops"
            register_demo_images(self.image_manager)
            self._launch_demo_for_prompt(self.demo_mode, push_stack=True)
        elif head == "components":
            if "available components" not in (self.stream_parser.buffer or ""):
                self.show_welcome(push_stack=True)
            cols, _ = self.screen.get_size()
            right_w = (cols - max(30, min(46, int(cols * 0.35))) - 1) if cols >= 84 else cols
            blk, _ = self._evaluate_and_render_doc(max(24, right_w - 4))
            target_y = 0
            for idx, line in enumerate(blk.lines):
                if "available components" in strip_ansi(line):
                    target_y = idx
                    break
            self.scroll_y = target_y
            self.active_pane = "UI"
            self.toast_message = "Jumped to available components"
        else:
            self.toast_message = f"Unknown command: :{cmd}"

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
                    skill_name = str(st.params.get("query") or (st.ordered_args[1] if len(st.ordered_args) > 1 else ""))
                    item_id = st.ordered_args[2] if len(st.ordered_args) > 2 else (foc.drill_payload or {}).get("id")
                    source = (
                        str(st.ordered_args[3])
                        if len(st.ordered_args) > 3
                        else str((self.last_tool_data or {}).get("source") or "")
                    )
                    if self.demo_mode:
                        self._launch_demo_for_prompt(skill_name or title, push_stack=True)
                    else:
                        sk = self.skill_registry.get(skill_name)
                        if sk is not None:
                            self._launch_skill_detail(
                                sk,
                                item_id=str(item_id or ""),
                                title=title,
                                source=source,
                                push_stack=True,
                            )
                        else:
                            self.launch_prompt(f"Show full details for {title} (id={item_id})", push_stack=True)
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

        if key == "CTRL_C":
            self.running = False
            return

        if key in ("CTRL_P", "ALT_SPACE"):
            self.palette_open = not self.palette_open
            self.need_redraw = True
            return

        if self.palette_open:
            if key in ("ESC", "q"):
                self.palette_open = False
            elif key in ("j", "DOWN", "TAB"):
                self.palette_idx = (self.palette_idx + 1) % len(PALETTE_ITEMS)
            elif key in ("k", "UP", "SHIFT_TAB"):
                self.palette_idx = (self.palette_idx - 1) % len(PALETTE_ITEMS)
            elif key == "CR":
                _, _, action_cmd = PALETTE_ITEMS[self.palette_idx]
                self.palette_open = False
                if action_cmd.startswith(":"):
                    self._run_command(action_cmd)
                elif action_cmd.startswith("key:"):
                    self._handle_key(action_cmd.split(":", 1)[1])
            self.need_redraw = True
            return

        if key in ("SCROLL_UP", "SCROLL_DOWN"):
            step = -3 if key == "SCROLL_UP" else 3
            if self.active_pane == "CHAT" and len(self.chat_log) > 2:
                self.chat_scroll_y = max(0, self.chat_scroll_y + step)
            else:
                self.scroll_y = max(0, self.scroll_y + step)
            self.need_redraw = True
            return

        # 1. Inline Input Field Editing
        if self.bottom_mode == "input":
            if key == "ESC":
                self.bottom_mode = None
                self.bottom_target = None
            elif key == "CR":
                val = self.bottom_buffer
                target = self.bottom_target
                self.bottom_mode = None
                self.bottom_target = None
                if target is not None:
                    if target.binding_var:
                        self.state_store[target.binding_var] = val
                    elif target.state_key:
                        self.state_store[target.state_key] = val
                    if target.form_name:
                        self.form_state.setdefault(target.form_name, {})[target.name] = {"value": val, "componentType": "input", "rules": target.rules}
                    else:
                        self.page_fields[target.name] = {"value": val, "componentType": "input", "rules": target.rules}
            elif key == "BS":
                self.bottom_buffer = self.bottom_buffer[:-1]
            elif len(key) == 1 and key.isprintable():
                self.bottom_buffer += key
            self.need_redraw = True
            return

        # 2. Vim INSERT / COMMAND / SEARCH Modes
        if self.vim_mode == "INSERT":
            if key == "ESC":
                self.vim_mode = "NORMAL"
            elif key == "TAB":
                self.vim_mode = "NORMAL"
                self.active_pane = "UI"
            elif key == "CR":
                txt = self.chat_input.strip()
                self.chat_input = ""
                self.vim_mode = "NORMAL"
                if txt:
                    matched = None if self.demo_mode else self.skill_registry.match(txt)
                    edit_mode = is_refinement_prompt(txt, self.stream_parser.buffer, matched)
                    self.launch_prompt(txt, edit_mode=edit_mode, push_stack=edit_mode)
            elif key == "BS":
                self.chat_input = self.chat_input[:-1]
            elif len(key) == 1 and key.isprintable():
                self.chat_input += key
            self.need_redraw = True
            return

        if self.vim_mode == "COMMAND":
            if key == "ESC":
                self.vim_mode = "NORMAL"
                self.command_buffer = ""
            elif key == "CR":
                cmd = self.command_buffer
                self.command_buffer = ""
                self.vim_mode = "NORMAL"
                self._run_command(cmd)
            elif key == "BS":
                self.command_buffer = self.command_buffer[:-1]
            elif len(key) == 1 and key.isprintable():
                self.command_buffer += key
            self.need_redraw = True
            return

        if self.vim_mode == "SEARCH":
            if key == "ESC":
                self.vim_mode = "NORMAL"
                self.search_query = ""
            elif key == "CR":
                self.vim_mode = "NORMAL"
            elif key == "BS":
                self.search_query = self.search_query[:-1]
            elif len(key) == 1 and key.isprintable():
                self.search_query += key
            self.need_redraw = True
            return

        # 3. Overlays (Help / Inspector / Select / Modal)
        if self.show_help and key in ("ESC", "q", "?"):
            self.show_help = False
            self.need_redraw = True
            return
        if self.show_inspector and key in ("ESC", "q", "e"):
            self.show_inspector = False
            self.need_redraw = True
            return
        if self.select_target is not None:
            opts = self.select_target.options or []
            if key in ("ESC", "q"):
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
        if self.active_modal is not None and key in ("ESC", "q"):
            if self.active_modal.binding_var:
                self.state_store[self.active_modal.binding_var] = False
            self.need_redraw = True
            return

        # 4. Global NORMAL Mode Vim Bindings
        if key == "q":
            self.running = False
            return
        if key == "ESC":
            if self.raw_mode:
                self.raw_mode = False
            elif self.search_query:
                self.search_query = ""
            else:
                self.running = False
            self.need_redraw = True
            return
        if key == "TAB":
            self.active_pane = "CHAT" if self.active_pane == "UI" else "UI"
            self.need_redraw = True
            return
        if key in ("i", "a"):
            self.vim_mode = "INSERT"
            self.active_pane = "CHAT"
            self.need_redraw = True
            return
        if key == ":":
            self.vim_mode = "COMMAND"
            self.command_buffer = ""
            self.need_redraw = True
            return
        if key == "/":
            self.vim_mode = "SEARCH"
            self.search_query = ""
            self.need_redraw = True
            return
        if key == "?":
            self.show_help = not self.show_help
            self.need_redraw = True
            return
        if key == "e":
            self.show_inspector = not self.show_inspector
            self.need_redraw = True
            return
        if key == "r":
            self.raw_mode = not self.raw_mode
            self.need_redraw = True
            return
        if key == "t":
            for ent in self.chat_log:
                if ent.traces:
                    ent.trace_collapsed = not ent.trace_collapsed
            self.need_redraw = True
            return
        if key in ("BS", "u"):
            self._pop_history()
            return

        if key == "g":
            if self._last_g:
                if self.active_pane == "CHAT":
                    self.chat_scroll_y = 0
                else:
                    self.scroll_y = 0
                    self.focus_idx = 0
                self._last_g = False
            else:
                self._last_g = True
            self.need_redraw = True
            return
        self._last_g = False

        if key in ("G", "END"):
            if self.active_pane == "CHAT":
                self.chat_scroll_y = 10**6
            else:
                self.scroll_y = 10**6
                if self.focusables:
                    self.focus_idx = len(self.focusables) - 1
            self.need_redraw = True
            return
        if key in ("CTRL_D", "PGDN"):
            _, rows = self.screen.get_size()
            delta = max(4, (rows - 3) // 2)
            if self.active_pane == "CHAT":
                self.chat_scroll_y += delta
            else:
                self.scroll_y += delta
            self.need_redraw = True
            return
        if key in ("CTRL_U", "PGUP"):
            _, rows = self.screen.get_size()
            delta = max(4, (rows - 3) // 2)
            if self.active_pane == "CHAT":
                self.chat_scroll_y = max(0, self.chat_scroll_y - delta)
            else:
                self.scroll_y = max(0, self.scroll_y - delta)
            self.need_redraw = True
            return

        if key in ("j", "DOWN"):
            if self.active_pane == "CHAT":
                self.chat_scroll_y += 1
            else:
                self.scroll_y += 1
            self.need_redraw = True
            return

        if key in ("k", "UP"):
            if self.active_pane == "CHAT":
                self.chat_scroll_y = max(0, self.chat_scroll_y - 1)
            else:
                self.scroll_y = max(0, self.scroll_y - 1)
            self.need_redraw = True
            return

        if key in ("l", "RIGHT", "w", "J"):
            if self.active_pane == "CHAT":
                self.chat_scroll_y += 1
            elif key in ("l", "RIGHT") and self.focusables and self.focusables[self.focus_idx].kind == "slider":
                f = self.focusables[self.focus_idx]
                cur = float(f.value[0]) if isinstance(f.value, list) else float(f.value or f.min_val)
                if f.binding_var:
                    self.state_store[f.binding_var] = [min(f.max_val, cur + f.step)]
            elif self.focusables:
                self.focus_idx = (self.focus_idx + 1) % len(self.focusables)
                self._ensure_focus_visible()
            else:
                self.scroll_y += 1
            self.need_redraw = True
            return

        if key in ("SHIFT_TAB", "h", "LEFT", "b", "K"):
            if self.active_pane == "CHAT":
                self.chat_scroll_y = max(0, self.chat_scroll_y - 1)
            elif key in ("h", "LEFT") and self.focusables and self.focusables[self.focus_idx].kind == "slider":
                f = self.focusables[self.focus_idx]
                cur = float(f.value[0]) if isinstance(f.value, list) else float(f.value or f.min_val)
                if f.binding_var:
                    self.state_store[f.binding_var] = [max(f.min_val, cur - f.step)]
            elif self.focusables:
                self.focus_idx = (self.focus_idx - 1) % len(self.focusables)
                self._ensure_focus_visible()
            else:
                self.scroll_y = max(0, self.scroll_y - 1)
            self.need_redraw = True
            return

        if key in ("CR", " "):
            if self.active_pane == "UI":
                self._activate_focused()
            else:
                self.vim_mode = "INSERT"
            self.need_redraw = True
            return

    async def run(self, initial_prompt: str) -> None:
        self.running = True
        self.screen.enter(on_resize=lambda _c, _r: self._mark_dirty())
        try:
            if initial_prompt.strip():
                self.launch_prompt(initial_prompt, edit_mode=False, push_stack=False)
            else:
                self.show_welcome()
                self.active_pane = "CHAT"
                self.vim_mode = "INSERT"
            last_spin = time.monotonic()
            while self.running:
                now = time.monotonic()
                if self.is_streaming and (now - last_spin) >= 0.10:
                    self.spinner_idx += 1
                    last_spin = now
                    self.need_redraw = True
                if self.need_redraw:
                    self._render_ui()
                    self.need_redraw = False
                key = self.screen.read_key_nonblocking(timeout=0.03 if self.is_streaming else 0.15)
                if key is not None:
                    self._handle_key(key)
                else:
                    await asyncio.sleep(0)
        finally:
            self._cancel_stream()
            self.screen.exit()
