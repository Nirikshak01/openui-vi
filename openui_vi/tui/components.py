"""Complete 100% OpenUI Library + Chat Library TUI component renderer."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..lang.evaluator import ActionStep, ActionValue, BindingRef, ElementNode, EvaluationResult
from .ansi import (
    BG_DANGER,
    BG_FOCUS,
    BG_INFO,
    BG_NEUTRAL,
    BG_PRIMARY,
    BG_SUCCESS,
    BG_WARN,
    BOLD,
    DIM,
    FG_ACCENT,
    FG_BORDER,
    FG_CARD_BORDER,
    FG_CYAN,
    FG_GREEN,
    FG_HEADER,
    FG_MUTED,
    FG_ORANGE,
    FG_RED,
    FG_SUBTITLE,
    FG_TEXT,
    FG_YELLOW,
    ITALIC,
    RESET,
    REVERSE,
    get_border_set,
    get_text_style,
    pad_ansi,
    truncate_ansi,
    visible_len,
    wrap_plain,
)
from .charts import (
    render_1d_chart,
    render_bar_chart,
    render_candlestick_chart,
    render_horizontal_bar_chart,
    render_line_or_area_chart,
    render_radar_chart,
    render_scatter_chart,
)
from .diagrams import render_flow_diagram
from .image import ImageManager
from .markdown import format_unicode_math, highlight_code_line, render_markdown
from .widgets_extra import render_calendar, render_citation, render_funnel_chart, render_skeleton, render_tool_status


@dataclass
class Focusable:
    id: str
    kind: str  # button | input | checkbox | select | tab | accordion | slider | radio | chip | option | card | editable_cell
    label: str
    doc_row: int
    doc_col: int
    width: int
    action: ActionValue | None = None
    binding_var: str | None = None
    name: str = ""
    form_name: str | None = None
    value: Any = None
    checked: bool = False
    options: list[dict[str, str]] = field(default_factory=list)
    rules: dict[str, Any] | None = None
    state_key: str | None = None
    tab_value: str | None = None
    item_name: str | None = None
    min_val: float = 0.0
    max_val: float = 100.0
    step: float = 1.0
    multi: bool = False
    drill_payload: dict[str, Any] | None = None


@dataclass
class ImageSlot:
    url: str
    alt: str
    doc_row: int
    doc_col: int
    cols: int
    rows: int


@dataclass
class ModalSpec:
    title: str
    children: list[Any]
    binding_var: str | None = None
    size: str = "md"


@dataclass
class RenderedBlock:
    lines: list[str] = field(default_factory=list)
    focusables: list[Focusable] = field(default_factory=list)
    images: list[ImageSlot] = field(default_factory=list)
    modals: list[ModalSpec] = field(default_factory=list)


class RenderContext:
    def __init__(
        self,
        width: int,
        state: dict[str, Any],
        form_state: dict[str, dict[str, dict[str, Any]]],
        page_fields: dict[str, dict[str, Any]],
        validation_errors: dict[str, str],
        image_manager: ImageManager | None = None,
        focused_id: str | None = None,
    ) -> None:
        self.width = max(24, width)
        self.state = state
        self.form_state = form_state
        self.page_fields = page_fields
        self.validation_errors = validation_errors
        self.image_manager = image_manager
        self.focused_id = focused_id
        self.form_name: str | None = None
        self.seq = 0
        self.sources: list[dict[str, Any]] = []
        self.modals: list[ModalSpec] = []

    def next_id(self, prefix: str) -> str:
        self.seq += 1
        return f"{prefix}_{self.seq}"

    def is_focused(self, fid: str) -> bool:
        return self.focused_id == fid

    def get_field_value(self, name: str, binding_var: str | None, fallback: Any) -> Any:
        if binding_var and binding_var in self.state and self.state[binding_var] is not None:
            return self.state[binding_var]
        if self.form_name and self.form_name in self.form_state and name in self.form_state[self.form_name]:
            return self.form_state[self.form_name][name].get("value")
        if name in self.page_fields:
            return self.page_fields[name].get("value")
        return fallback

    def register_field(
        self,
        name: str,
        component_type: str,
        value: Any,
        rules: Any,
        binding_var: str | None,
    ) -> None:
        entry = {
            "name": name,
            "value": value,
            "componentType": component_type,
            "rules": rules if isinstance(rules, dict) else None,
            "binding_var": binding_var,
        }
        if self.form_name:
            self.form_state.setdefault(self.form_name, {})[name] = entry
        else:
            self.page_fields[name] = entry


def _arg(node: ElementNode, idx: int, prop_name: str | None = None, default: Any = None) -> Any:
    if prop_name and prop_name in node.props:
        val = node.props[prop_name]
        return default if val is None else val
    if idx < len(node.ordered_args):
        val = node.ordered_args[idx]
        return default if val is None else val
    return default


def _binding(node: ElementNode, idx: int, prop_name: str | None = None) -> str | None:
    if prop_name and prop_name in node.bindings:
        return node.bindings[prop_name]
    if str(idx) in node.bindings:
        return node.bindings[str(idx)]
    val = _arg(node, idx, prop_name)
    if isinstance(val, BindingRef):
        return val.target
    return None


def _resolve_val(v: Any, ctx: RenderContext) -> Any:
    if isinstance(v, BindingRef):
        return ctx.state.get(v.target)
    return v


def _shift_block(blk: RenderedBlock, dy: int, dx: int) -> tuple[list[Focusable], list[ImageSlot]]:
    focs: list[Focusable] = []
    for f in blk.focusables:
        focs.append(
            Focusable(
                id=f.id,
                kind=f.kind,
                label=f.label,
                doc_row=f.doc_row + dy,
                doc_col=f.doc_col + dx,
                width=f.width,
                action=f.action,
                binding_var=f.binding_var,
                name=f.name,
                form_name=f.form_name,
                value=f.value,
                checked=f.checked,
                options=f.options,
                rules=f.rules,
                state_key=f.state_key,
                tab_value=f.tab_value,
                item_name=f.item_name,
                min_val=f.min_val,
                max_val=f.max_val,
                step=f.step,
                multi=f.multi,
                drill_payload=f.drill_payload,
            )
        )
    imgs: list[ImageSlot] = []
    for im in blk.images:
        imgs.append(
            ImageSlot(
                url=im.url,
                alt=im.alt,
                doc_row=im.doc_row + dy,
                doc_col=im.doc_col + dx,
                cols=im.cols,
                rows=im.rows,
            )
        )
    return focs, imgs


def _compose_vertical(blocks: list[RenderedBlock], gap_lines: int = 0) -> RenderedBlock:
    lines: list[str] = []
    focs: list[Focusable] = []
    imgs: list[ImageSlot] = []
    modals: list[ModalSpec] = []
    first = True
    for blk in blocks:
        modals.extend(blk.modals)
        if not blk.lines:
            continue
        if not first and gap_lines > 0:
            lines.extend([""] * gap_lines)
        first = False
        base_y = len(lines)
        lines.extend(blk.lines)
        sf, si = _shift_block(blk, base_y, 0)
        focs.extend(sf)
        imgs.extend(si)
    return RenderedBlock(lines=lines, focusables=focs, images=imgs, modals=modals)


def _compose_horizontal(blocks: list[RenderedBlock], col_widths: list[int] | None = None, gap: int = 2) -> RenderedBlock:
    non_empty: list[RenderedBlock] = []
    widths: list[int] = []
    for idx, blk in enumerate(blocks):
        if blk and blk.lines:
            non_empty.append(blk)
            if col_widths and idx < len(col_widths):
                widths.append(col_widths[idx])
            else:
                widths.append(max(visible_len(l) for l in blk.lines))
    if not non_empty:
        return RenderedBlock()

    max_h = max(len(b.lines) for b in non_empty)
    lines: list[str] = []
    focs: list[Focusable] = []
    imgs: list[ImageSlot] = []
    modals: list[ModalSpec] = []
    sep = " " * gap

    col_offsets: list[int] = []
    cur_x = 0
    for c, w in enumerate(widths):
        if c > 0:
            cur_x += gap
        col_offsets.append(cur_x)
        cur_x += w

    for row in range(max_h):
        parts: list[str] = []
        for c, blk in enumerate(non_empty):
            if c > 0:
                parts.append(sep)
            raw = blk.lines[row] if row < len(blk.lines) else ""
            parts.append(pad_ansi(truncate_ansi(raw, widths[c]), widths[c]))
        lines.append("".join(parts))

    for c, blk in enumerate(non_empty):
        _, si = _shift_block(blk, 0, col_offsets[c])
        sf, _ = _shift_block(blk, 0, col_offsets[c])
        focs.extend(sf)
        imgs.extend(si)
        modals.extend(blk.modals)

    return RenderedBlock(lines=lines, focusables=focs, images=imgs, modals=modals)


def _wrap_box(
    inner: RenderedBlock,
    width: int,
    border_col: str = FG_CARD_BORDER,
    title: str | None = None,
    focused: bool = False,
) -> RenderedBlock:
    bs = get_border_set()
    ts = get_text_style()
    bcol = f"{BOLD}{FG_YELLOW}" if focused else border_col
    inner_w = max(8, width - 4)
    lines: list[str] = []
    if title:
        lbl = f" {truncate_ansi(title, max(4, inner_w - 2))} "
        rem = max(0, width - 3 - visible_len(lbl))
        lines.append(f"{bcol}{bs.tl}{bs.h}{RESET}{BOLD}{FG_HEADER}{lbl}{RESET}{bcol}{bs.h * rem}{bs.tr}{RESET}")
    else:
        lines.append(f"{bcol}{bs.tl}{bs.h * (width - 2)}{bs.tr}{RESET}")

    content = inner.lines or [""]
    if ts.card_gap_y > 0:
        lines.append(f"{bcol}{bs.v}{RESET}{' ' * (width - 2)}{bcol}{bs.v}{RESET}")
    for l in content:
        padded = pad_ansi(truncate_ansi(l, inner_w), inner_w)
        lines.append(f"{bcol}{bs.v}{RESET} {padded} {bcol}{bs.v}{RESET}")
    if ts.card_gap_y > 0:
        lines.append(f"{bcol}{bs.v}{RESET}{' ' * (width - 2)}{bcol}{bs.v}{RESET}")

    lines.append(f"{bcol}{bs.bl}{bs.h * (width - 2)}{bs.br}{RESET}")
    sf, si = _shift_block(inner, 1 + ts.card_gap_y, 2)
    return RenderedBlock(lines=lines, focusables=sf, images=si, modals=list(inner.modals))


_BADGE_STYLE = {
    "neutral": BG_NEUTRAL,
    "gray": BG_NEUTRAL,
    "info": BG_INFO,
    "success": BG_SUCCESS,
    "green": BG_SUCCESS,
    "warning": BG_WARN,
    "danger": BG_DANGER,
    "red": BG_DANGER,
    "error": BG_DANGER,
}

_CALLOUT_STYLE = {
    "info": (" ", FG_CYAN),
    "success": (" ", FG_GREEN),
    "warning": (" ", FG_YELLOW),
    "error": (" ", FG_RED),
    "neutral": ("● ", FG_MUTED),
}

_ICON_GLYPHS = {
    "star": "★",
    "heart": "♥",
    "flame": "🔥",
    "fire": "🔥",
    "sparkles": "✦",
    "check": "✓",
    "check-circle": "",
    "alert-triangle": "",
    "info": "",
    "search": "",
    "calendar": "",
    "clock": "",
    "tv": "",
    "film": "",
    "play": "▶",
    "link": "",
    "external-link": "↗",
    "trending-up": "▲",
    "trending-down": "▼",
    "code": "",
    "cpu": "",
    "database": "",
    "activity": "⚡",
    "user": "",
    "users": "",
    "bookmark": "",
    "copy": "",
}


def _icon_glyph(name: Any) -> str:
    if isinstance(name, ElementNode) and name.type_name == "Icon":
        n = str(_arg(name, 0, "name", ""))
        return _ICON_GLYPHS.get(n.lower(), "◆")
    s = str(name or "").lower()
    return _ICON_GLYPHS.get(s, "◆")


def _extract_chart_series(raw_series: Any) -> list[tuple[str, list[float]]]:
    out: list[tuple[str, list[float]]] = []
    if not isinstance(raw_series, list):
        return out
    for s in raw_series:
        if isinstance(s, ElementNode) and s.type_name in ("Series", "ScatterSeries"):
            sname = str(_arg(s, 0, "category", _arg(s, 0, "name", "Series")))
            vals = _arg(s, 1, "values", [])
            if isinstance(vals, list):
                out.append((sname, [float(v) if isinstance(v, (int, float)) else 0.0 for v in vals]))
        elif isinstance(s, dict):
            sname = str(s.get("category") or s.get("name") or "Series")
            vals = s.get("values") or []
            if isinstance(vals, list):
                out.append((sname, [float(v) if isinstance(v, (int, float)) else 0.0 for v in vals]))
    return out


def _render_image_area(src: str, alt: str, width: int, height: int, ctx: RenderContext) -> RenderedBlock:
    cols = max(12, min(width, 36))
    rows = max(5, min(height, 14))
    if not src:
        txt = f"{FG_MUTED}[🖼 {alt or 'image'}]{RESET}"
        return RenderedBlock(lines=[truncate_ansi(txt, width)])

    mgr = ctx.image_manager
    if mgr is None:
        return RenderedBlock(lines=[f"{FG_MUTED}[🖼 {truncate_ansi(alt or src, width - 5)}]{RESET}"])

    mgr.request_fetch(src)
    status = mgr.get_status(src)

    if status == "ready":
        if mgr.protocol == "halfblock":
            hb_lines = mgr.get_halfblock_lines(src, cols, rows) or []
            return RenderedBlock(lines=hb_lines)
        if mgr.protocol in ("kitty", "sixel"):
            # Reserve exact blank cells + register ImageSlot for overlay emission
            lines = [" " * cols for _ in range(rows)]
            slot = ImageSlot(url=src, alt=alt, doc_row=0, doc_col=0, cols=cols, rows=rows)
            return RenderedBlock(lines=lines, images=[slot])

    # Loading skeleton or error placeholder of exact height so layout never shifts!
    label = "⚠ Image failed" if status == "error" else f"🖼 {alt or 'Loading image...'}"
    lines = [f"{FG_BORDER}┌{'─' * (cols - 2)}┐{RESET}"]
    mid = rows // 2
    for r in range(1, rows - 1):
        if r == mid:
            txt = pad_ansi(truncate_ansi(label, cols - 4), cols - 4)
            lines.append(f"{FG_BORDER}│{RESET} {FG_MUTED}{txt}{RESET} {FG_BORDER}│{RESET}")
        else:
            lines.append(f"{FG_BORDER}│{' ' * (cols - 2)}│{RESET}")
    lines.append(f"{FG_BORDER}└{'─' * (cols - 2)}┘{RESET}")
    return RenderedBlock(lines=lines)


def _render_children(children: Any, ctx: RenderContext, width: int, direction: str = "column", gap: str = "m") -> RenderedBlock:
    if not isinstance(children, list):
        return RenderedBlock()
    valid = [c for c in children if c is not None]
    if not valid:
        return RenderedBlock()
    if direction == "row":
        n = len(valid)
        # If row consists of compact inline controls/buttons, use natural widths with clean spacing
        compact_types = {"Input", "Select", "Checkbox", "Toggle", "Button", "Buttons", "Tag", "TagBlock", "Badge", "IconButton"}
        all_compact = all(isinstance(c, ElementNode) and c.type_name in compact_types for c in valid)
        if all_compact:
            max_each = max(16, (width - (n - 1) * 3) // n)
            blks = [render_node(c, ctx, max_each) for c in valid]
            return _compose_horizontal(blks, col_widths=None, gap=3)
        col_w = max(14, (width - (n - 1) * 2) // n)
        blks = [render_node(c, ctx, col_w) for c in valid]
        return _compose_horizontal(blks, [col_w] * len(blks), gap=2)
    gap_lines = 0 if gap in ("none", "xs") else 1
    return _compose_vertical([render_node(c, ctx, width) for c in valid], gap_lines=gap_lines)


def _render_inline_card_atom(node: Any, ctx: RenderContext, width: int) -> RenderedBlock:
    if not isinstance(node, ElementNode):
        return RenderedBlock(lines=wrap_plain(str(node or ""), width))
    t = node.type_name
    if t == "Text":
        txt = format_unicode_math(str(_arg(node, 0, "text", "")))
        return RenderedBlock(lines=[f"{FG_TEXT}{truncate_ansi(txt, width)}{RESET}"])
    if t == "BoldText":
        txt = format_unicode_math(str(_arg(node, 0, "text", "")))
        return RenderedBlock(lines=[f"{BOLD}{FG_HEADER}{truncate_ansi(txt, width)}{RESET}"])
    if t == "IconText":
        icon = _icon_glyph(_arg(node, 0, "icon", ""))
        txt = str(_arg(node, 1, "text", ""))
        return RenderedBlock(lines=[truncate_ansi(f"{FG_ACCENT}{icon}{RESET} {FG_TEXT}{txt}{RESET}", width)])
    if t in ("ImageText", "ImageTextLarge"):
        src = str(_arg(node, 0, "imageSrc", _arg(node, 0, "src", "")))
        txt = str(_arg(node, 1, "text", ""))
        sub = _arg(node, 2, "subtext")
        img_blk = _render_image_area(src, txt, min(14, width), 4 if t == "ImageText" else 6, ctx)
        txt_blk = RenderedBlock(
            lines=[f"{BOLD}{FG_TEXT}{truncate_ansi(txt, max(8, width - 16))}{RESET}"]
            + ([f"{FG_MUTED}{truncate_ansi(str(sub), max(8, width - 16))}{RESET}"] if sub else [])
        )
        return _compose_horizontal([img_blk, txt_blk], gap=2)
    if t in ("MetricIndicatorInline", "MetricIndicatorWithStrikethrough"):
        val = str(_arg(node, 0, "value", ""))
        old_or_lbl = str(_arg(node, 1, "subText", _arg(node, 1, "originalValue", "")))
        line = f"{BOLD}{FG_GREEN}{val}{RESET}"
        if old_or_lbl:
            line += f" {DIM}{FG_MUTED}{old_or_lbl}{RESET}"
        return RenderedBlock(lines=[truncate_ansi(line, width)])
    return render_node(node, ctx, width)


def _render_card_block(
    items: list[Any],
    item_renderer,
    block_action: ActionValue | None,
    ctx: RenderContext,
    width: int,
) -> RenderedBlock:
    if not items:
        return RenderedBlock()
    cols = 3 if width >= 96 and len(items) >= 3 else (2 if width >= 54 and len(items) >= 2 else 1)
    gap = 2
    col_w = max(18, (width - (cols - 1) * gap) // cols)
    rows_blks: list[RenderedBlock] = []
    for i in range(0, len(items), cols):
        row_items = items[i : i + cols]
        rendered_row = [item_renderer(it, col_w, block_action) for it in row_items]
        rows_blks.append(_compose_horizontal(rendered_row, [col_w] * len(rendered_row), gap=gap))
    return _compose_vertical(rows_blks, gap_lines=1)


def _render_table(node: ElementNode, ctx: RenderContext, width: int) -> RenderedBlock:
    arg1 = _arg(node, 0, "columns", [])
    col_defs: list[tuple[str, list[Any]]] = []

    if isinstance(arg1, list) and arg1 and isinstance(arg1[0], ElementNode) and arg1[0].type_name == "Col":
        for cnode in arg1:
            if isinstance(cnode, ElementNode) and cnode.type_name == "Col":
                lbl = str(_arg(cnode, 0, "label", ""))
                data = _arg(cnode, 1, "data", [])
                col_defs.append((lbl, data if isinstance(data, list) else []))
    elif isinstance(arg1, list) and isinstance(_arg(node, 1), list):
        headers = arg1
        rows = _arg(node, 1, None, [])
        for ci, h in enumerate(headers):
            col_defs.append((str(h), [r[ci] if isinstance(r, list) and ci < len(r) else "" for r in rows]))

    if not col_defs:
        return RenderedBlock(lines=[f"{FG_MUTED}(empty table){RESET}"])

    row_count = max(len(d) for _, d in col_defs)
    ncols = len(col_defs)
    cell_lines: list[list[RenderedBlock]] = []
    col_widths: list[int] = []
    max_cell_w = max(10, (width - 1 - ncols * 3) // ncols)

    for lbl, data in col_defs:
        cw = visible_len(lbl)
        col_cells: list[RenderedBlock] = []
        for ri in range(row_count):
            raw = data[ri] if ri < len(data) else ""
            if isinstance(raw, ElementNode):
                cblk = render_node(raw, ctx, max_cell_w)
            elif isinstance(raw, list):
                list_lines = [f"{FG_ACCENT}• {RESET}{FG_TEXT}{format_unicode_math(str(it))}{RESET}" for it in raw]
                cblk = RenderedBlock(lines=list_lines or [""])
            else:
                s = "" if raw is None else format_unicode_math(str(raw))
                cblk = RenderedBlock(lines=[f"{FG_TEXT}{s}{RESET}"])
            max_line_w = max((visible_len(l) for l in cblk.lines), default=0)
            cw = max(cw, max_line_w)
            col_cells.append(cblk)
        cell_lines.append(col_cells)
        col_widths.append(cw)

    max_content = max(ncols * 4, width - (1 + ncols * 3))
    total_c = sum(col_widths)
    if total_c > max_content:
        scale = max_content / total_c
        col_widths = [max(4, int(w * scale)) for w in col_widths]
        # Re-render ElementNode cells that exceed their scaled column width so nested tables/lists fit cleanly
        for ci, (_, data) in enumerate(col_defs):
            if col_widths[ci] < max_cell_w:
                for ri in range(row_count):
                    raw = data[ri] if ri < len(data) else ""
                    if isinstance(raw, ElementNode):
                        cell_lines[ci][ri] = render_node(raw, ctx, col_widths[ci])

    bs = get_border_set()

    def b_line(l: str, m: str, r: str) -> str:
        return f"{FG_BORDER}{l}" + m.join(bs.h * (w + 2) for w in col_widths) + f"{r}{RESET}"

    lines = [b_line(bs.tl, bs.tt, bs.tr)]
    hdr_cells = []
    for ci, (lbl, _) in enumerate(col_defs):
        t = pad_ansi(truncate_ansi(lbl, col_widths[ci]), col_widths[ci])
        hdr_cells.append(f" {BOLD}{FG_ACCENT}{t}{RESET} ")
    lines.append(f"{FG_BORDER}{bs.v}{RESET}" + f"{FG_BORDER}{bs.v}{RESET}".join(hdr_cells) + f"{FG_BORDER}{bs.v}{RESET}")
    lines.append(b_line(bs.lt, bs.x, bs.rt))

    has_multiline = any(
        len(cell_lines[ci][ri].lines) > 1
        for ci in range(ncols)
        for ri in range(row_count)
    )
    focs: list[Focusable] = []
    imgs: list[ImageSlot] = []
    for ri in range(row_count):
        ry = len(lines)
        row_h = max((len(cell_lines[ci][ri].lines) for ci in range(ncols)), default=1)
        for sub_y in range(row_h):
            row_cells = []
            byte_col = 1
            for ci in range(ncols):
                cblk = cell_lines[ci][ri]
                raw_line = cblk.lines[sub_y] if sub_y < len(cblk.lines) else ""
                clipped = pad_ansi(truncate_ansi(raw_line, col_widths[ci]), col_widths[ci])
                row_cells.append(f" {clipped} ")
                if sub_y == 0 and (cblk.focusables or cblk.images):
                    sf, si = _shift_block(cblk, ry, byte_col + 1)
                    focs.extend(sf)
                    imgs.extend(si)
                byte_col += col_widths[ci] + 3
            lines.append(f"{FG_BORDER}{bs.v}{RESET}" + f"{FG_BORDER}{bs.v}{RESET}".join(row_cells) + f"{FG_BORDER}{bs.v}{RESET}")
        if has_multiline and ri < row_count - 1:
            lines.append(b_line(bs.lt, bs.x, bs.rt))

    lines.append(b_line(bs.bl, bs.bt, bs.br))
    return RenderedBlock(lines=lines, focusables=focs, images=imgs)


def render_node(node: Any, ctx: RenderContext, width: int | None = None) -> RenderedBlock:
    w = max(12, width or ctx.width)
    if node is None:
        return RenderedBlock()
    if not isinstance(node, ElementNode):
        if isinstance(node, (str, int, float, bool)):
            return RenderedBlock(lines=[f"{FG_TEXT}{x}{RESET}" for x in wrap_plain(format_unicode_math(str(node)), w)])
        return RenderedBlock()

    t = node.type_name

    # ── Layout & Containers ──
    if t == "Stack":
        children = _arg(node, 0, "children", [])
        direction = str(_arg(node, 1, "direction", "column"))
        gap = str(_arg(node, 2, "gap", "m"))
        return _render_children(children, ctx, w, direction=direction, gap=gap)

    if t == "Grid":
        children = _arg(node, 0, "children", [])
        cols = max(1, int(_arg(node, 1, "columns", 2)))
        if not isinstance(children, list):
            return RenderedBlock()
        gap = 2
        col_w = max(14, (w - (cols - 1) * gap) // cols)
        rows_blks = []
        for i in range(0, len(children), cols):
            sl = [render_node(c, ctx, col_w) for c in children[i : i + cols] if c is not None]
            if sl:
                rows_blks.append(_compose_horizontal(sl, [col_w] * len(sl), gap=gap))
        return _compose_vertical(rows_blks, gap_lines=1)

    if t == "Card":
        # Supports both openuiLibrary Card(children, variant?, direction?, gap?)
        # and fixtures Card(title, children) and ChatCard(children, sources?)
        a0 = _arg(node, 0, "children")
        if "title" in node.props or isinstance(a0, str):
            title = str(_arg(node, 0, "title", ""))
            children = _arg(node, 1, "children", [])
            inner = _render_children(children, ctx, max(12, w - 4), "column", "m")
            return _wrap_box(inner, w, title=title)
        children = a0 if isinstance(a0, list) else []
        sources = node.props.get("sources")
        if isinstance(sources, list):
            ctx.sources = sources
        variant = _arg(node, 1, "variant")
        direction = _arg(node, 2, "direction", "column") if isinstance(variant, str) else "column"
        gap = _arg(node, 3, "gap", "m") if isinstance(variant, str) else "m"
        inner = _render_children(children, ctx, max(12, w - 4), str(direction), str(gap))
        if isinstance(sources, list) and sources:
            src_blk = render_node(ElementNode("Sources", {"sources": sources}, [sources]), ctx, max(12, w - 4))
            inner = _compose_vertical([inner, src_blk], gap_lines=1)
        if variant == "clear":
            return inner
        return _wrap_box(inner, w)

    if t in ("CardHeader", "InlineHeader"):
        title = _arg(node, 0, "title", "")
        subtitle = _arg(node, 1, "subtitle", _arg(node, 1, "description", ""))
        ts = get_text_style()
        if ts.color_mode == "vibrant":
            t_col, s_col = f"{BOLD}{FG_ACCENT}", f"{ITALIC}{FG_CYAN}"
        elif ts.color_mode == "minimal":
            t_col, s_col = f"{BOLD}{FG_HEADER}", f"{FG_MUTED}"
        elif ts.color_mode == "airy":
            t_col, s_col = f"{BOLD}{FG_HEADER}", f"{ITALIC}{FG_ACCENT}"
        else:
            t_col, s_col = f"{BOLD}{FG_HEADER}", f"{ITALIC}{FG_SUBTITLE}"
        lines: list[str] = []
        if title:
            prefixed = f"{ts.header_prefix}{title}" if ts.header_prefix else str(title)
            for l in wrap_plain(format_unicode_math(prefixed), w):
                lines.append(f"{t_col}{l}{RESET}")
        if subtitle:
            for l in wrap_plain(format_unicode_math(str(subtitle)), w):
                lines.append(f"{s_col}{l}{RESET}")
        return RenderedBlock(lines=lines)

    if t in ("Divider", "Separator"):
        lbl = _arg(node, 0, "label")
        if isinstance(lbl, str) and lbl and lbl not in ("horizontal", "vertical"):
            tag = f" {lbl} "
            side = max(2, (w - visible_len(tag)) // 2)
            rside = max(2, w - side - visible_len(tag))
            return RenderedBlock(lines=[f"{FG_BORDER}{'─' * side}{FG_SUBTITLE}{tag}{FG_BORDER}{'─' * rside}{RESET}"])
        return RenderedBlock(lines=[f"{FG_BORDER}{'─' * w}{RESET}"])

    if t == "Tabs":
        items = _arg(node, 0, "items", [])
        if not isinstance(items, list) or not items:
            return RenderedBlock()
        tab_id = ctx.next_id("tabs")
        state_key = f"__tab_{node.statement_id or tab_id}"
        tab_defs = []
        for idx, it in enumerate(items):
            if isinstance(it, ElementNode) and it.type_name == "TabItem":
                tab_defs.append(
                    (
                        str(_arg(it, 0, "value", idx + 1)),
                        str(_arg(it, 1, "trigger", f"Tab {idx + 1}")),
                        _arg(it, 2, "content", []),
                    )
                )
        if not tab_defs:
            return RenderedBlock()
        active_val = ctx.state.get(state_key, tab_defs[0][0])
        bar_parts: list[str] = []
        focs: list[Focusable] = []
        x_pos = 0
        active_content: list[Any] = tab_defs[0][2]
        for idx, (val, trig, content) in enumerate(tab_defs):
            if idx > 0:
                bar_parts.append("  ")
                x_pos += 2
            is_act = val == active_val
            if is_act:
                active_content = content
            fid = f"{tab_id}_{val}"
            focused = ctx.is_focused(fid)
            pill = f"[● {trig}]" if is_act else f"[  {trig}]"
            style = f"{BG_FOCUS}{BOLD}" if focused else (f"{FG_HEADER}{BOLD}" if is_act else f"{FG_MUTED}")
            bar_parts.append(f"{style}{pill}{RESET}")
            focs.append(
                Focusable(
                    id=fid,
                    kind="tab",
                    label=trig,
                    doc_row=0,
                    doc_col=x_pos,
                    width=visible_len(pill),
                    state_key=state_key,
                    tab_value=val,
                )
            )
            x_pos += visible_len(pill)
        bar_blk = RenderedBlock(lines=["".join(bar_parts)], focusables=focs)
        div_blk = RenderedBlock(lines=[f"{FG_BORDER}{'─' * w}{RESET}"])
        body_blk = _render_children(active_content, ctx, w, "column", "m")
        return _compose_vertical([bar_blk, div_blk, body_blk], gap_lines=0)

    if t in ("Accordion", "SectionBlock"):
        items = _arg(node, 0, "items", _arg(node, 0, "sections", []))
        foldable = _arg(node, 1, "isFoldable", True)
        if not isinstance(items, list):
            return RenderedBlock()
        acc_id = ctx.next_id("acc")
        blks: list[RenderedBlock] = []
        for idx, it in enumerate(items):
            if not isinstance(it, ElementNode):
                continue
            val = str(_arg(it, 0, "value", idx))
            trig = str(_arg(it, 1, "trigger", f"Section {idx + 1}"))
            content = _arg(it, 2, "content", [])
            state_key = f"__sec_{node.statement_id or acc_id}_{val}"
            is_open = ctx.state.get(state_key, idx == 0 or not foldable)
            fid = f"{acc_id}_{val}"
            focused = ctx.is_focused(fid)
            icon = "▾" if is_open else "▸"
            hdr_style = f"{BG_FOCUS}{BOLD}" if focused else f"{BOLD}{FG_HEADER}"
            hdr_line = f"{hdr_style}{icon} {trig}{RESET}"
            hdr_blk = RenderedBlock(
                lines=[hdr_line],
                focusables=[
                    Focusable(
                        id=fid,
                        kind="accordion",
                        label=trig,
                        doc_row=0,
                        doc_col=0,
                        width=visible_len(hdr_line),
                        state_key=state_key,
                        checked=bool(is_open),
                    )
                ],
            )
            if is_open:
                body_blk = _render_children(content, ctx, max(10, w - 2), "column", "s")
                indented_lines = [f"{FG_BORDER}│{RESET} {l}" for l in body_blk.lines]
                sf, si = _shift_block(body_blk, 0, 2)
                blks.append(_compose_vertical([hdr_blk, RenderedBlock(lines=indented_lines, focusables=sf, images=si, modals=body_blk.modals)]))
            else:
                blks.append(hdr_blk)
        return _compose_vertical(blks, gap_lines=1)

    if t == "Steps":
        items = _arg(node, 0, "items", [])
        if not isinstance(items, list):
            return RenderedBlock()
        blks = []
        for idx, it in enumerate(items):
            if isinstance(it, ElementNode):
                st_title = str(_arg(it, 0, "title", ""))
                details = str(_arg(it, 1, "details", ""))
                lines = [f"{FG_ACCENT}({idx + 1}){RESET} {BOLD}{FG_TEXT}{st_title}{RESET}"]
                if details:
                    for dl in wrap_plain(format_unicode_math(details), max(10, w - 4)):
                        lines.append(f"{FG_BORDER} │  {RESET}{FG_SUBTITLE}{dl}{RESET}")
                blks.append(RenderedBlock(lines=lines))
        return _compose_vertical(blks, gap_lines=0)

    if t == "Carousel":
        slides = _arg(node, 0, "children", [])
        if not isinstance(slides, list) or not slides:
            return RenderedBlock()
        cid = ctx.next_id("car")
        skey = f"__car_{node.statement_id or cid}"
        cur_idx = int(ctx.state.get(skey, 0)) % len(slides)
        slide_content = slides[cur_idx] if isinstance(slides[cur_idx], list) else [slides[cur_idx]]

        prev_id = f"{cid}_prev"
        next_id = f"{cid}_next"
        prev_lbl = "[ ◀ Prev ]"
        next_lbl = "[ Next ▶ ]"
        info = f" Slide {cur_idx + 1}/{len(slides)} "
        p_style = BG_FOCUS if ctx.is_focused(prev_id) else FG_CYAN
        n_style = BG_FOCUS if ctx.is_focused(next_id) else FG_CYAN
        nav_line = f"{p_style}{prev_lbl}{RESET}  {FG_MUTED}{info}{RESET}  {n_style}{next_lbl}{RESET}"
        nav_blk = RenderedBlock(
            lines=[nav_line],
            focusables=[
                Focusable(id=prev_id, kind="tab", label="Prev", doc_row=0, doc_col=0, width=len(prev_lbl), state_key=skey, tab_value=str((cur_idx - 1) % len(slides))),
                Focusable(id=next_id, kind="tab", label="Next", doc_row=0, doc_col=len(prev_lbl) + 2 + len(info) + 2, width=len(next_lbl), state_key=skey, tab_value=str((cur_idx + 1) % len(slides))),
            ],
        )
        body_blk = _render_children(slide_content, ctx, max(12, w - 4), "column", "s")
        return _wrap_box(_compose_vertical([nav_blk, body_blk], gap_lines=1), w, title="Carousel")

    if t == "Modal":
        title = str(_arg(node, 0, "title", "Modal"))
        open_val = _resolve_val(_arg(node, 1, "open", False), ctx)
        bvar = _binding(node, 1, "open")
        children = _arg(node, 2, "children", [])
        size = str(_arg(node, 3, "size", "md"))
        if open_val is True or open_val == "true":
            ctx.modals.append(ModalSpec(title=title, children=children if isinstance(children, list) else [], binding_var=bvar, size=size))
        return RenderedBlock()

    # ── Content & Media ──
    if t in ("TextContent", "Text"):
        txt = format_unicode_math(str(_arg(node, 0, "text", "")))
        size = str(_arg(node, 1, "size", _arg(node, 1, "variant", "default")))
        ts = get_text_style()
        style = FG_TEXT
        if size in ("large", "large-heavy", "heading"):
            style = f"{BOLD}{FG_ACCENT if ts.color_mode == 'vibrant' else FG_HEADER}"
        elif size == "small-heavy":
            style = f"{BOLD}{FG_CYAN if ts.color_mode == 'vibrant' else FG_SUBTITLE}"
        elif size == "small":
            style = FG_SUBTITLE if ts.color_mode == "vibrant" else FG_MUTED
        elif ts.color_mode == "minimal":
            style = FG_SUBTITLE
        return RenderedBlock(lines=[f"{style}{l}{RESET}" for l in wrap_plain(txt, w)])

    if t == "BoldText":
        txt = format_unicode_math(str(_arg(node, 0, "text", "")))
        return RenderedBlock(lines=[f"{BOLD}{FG_TEXT}{l}{RESET}" for l in wrap_plain(txt, w)])

    if t in ("MarkDownRenderer", "Markdown", "InlineMarkdownRenderer", "TextBlock"):
        return RenderedBlock(lines=render_markdown(str(_arg(node, 0, "textMarkdown", _arg(node, 0, "text", ""))), w))

    if t == "CodeBlock":
        lang = str(_arg(node, 0, "language", "text"))
        code = str(_arg(node, 1, "codeString", ""))
        iw = max(8, w - 4)
        clines = [highlight_code_line(truncate_ansi(l.rstrip("\r"), iw, ""), lang) for l in code.splitlines()] or [""]
        return _wrap_box(RenderedBlock(lines=clines), w, border_col=FG_CARD_BORDER, title=lang)

    if t in ("Callout", "TextCallout"):
        variant = str(_arg(node, 0, "variant", "info"))
        title = format_unicode_math(str(_arg(node, 1, "title", "")))
        desc = format_unicode_math(str(_arg(node, 2, "description", "")))
        visible = _resolve_val(_arg(node, 3, "visible", True), ctx)
        if visible is False:
            return RenderedBlock()
        icon, col = _CALLOUT_STYLE.get(variant, _CALLOUT_STYLE["info"])
        lines = [f"{col}┃ {BOLD}{icon}{title}{RESET}"]
        if desc:
            for dl in wrap_plain(desc, max(8, w - 3)):
                lines.append(f"{col}┃ {RESET}{FG_TEXT}{dl}{RESET}")
        return RenderedBlock(lines=lines)

    if t in ("Quote", "Blockquote"):
        quote_txt = format_unicode_math(str(_arg(node, 0, "text", "")))
        author = str(_arg(node, 1, "author", "") or "")
        lines = [f"{FG_ACCENT}┃ {ITALIC}{FG_SUBTITLE}{ql}{RESET}" for ql in wrap_plain(quote_txt, max(8, w - 3))]
        if author:
            lines.append(f"{FG_ACCENT}┃ {RESET}{FG_MUTED}— {truncate_ansi(author, max(8, w - 5))}{RESET}")
        return RenderedBlock(lines=lines)

    if t == "Hero":
        title = format_unicode_math(str(_arg(node, 0, "title", "")))
        subtitle = format_unicode_math(str(_arg(node, 1, "subtitle", "") or ""))
        iw = max(12, w - 4)
        def _center_line(txt: str, style: str) -> str:
            t_vis = truncate_ansi(txt, iw)
            pad_l = max(0, (iw - visible_len(t_vis)) // 2)
            return (" " * pad_l) + f"{style}{t_vis}{RESET}"
        inner = ["", _center_line(title, f"{BOLD}{FG_HEADER}")]
        if subtitle:
            inner.append(_center_line(subtitle, FG_ACCENT))
        inner.append("")
        return _wrap_box(RenderedBlock(lines=inner), w, border_col=FG_ACCENT)

    if t == "ImageCard":
        src = str(_arg(node, 0, "src", ""))
        title = format_unicode_math(str(_arg(node, 1, "title", "")))
        subtitle = format_unicode_math(str(_arg(node, 2, "subtitle", "") or ""))
        badge = _arg(node, 3, "badge")
        action = _arg(node, 4, "action")
        iw = max(10, w - 4)
        img_h = 5 if w < 32 else 6
        parts = [_render_image_area(src, title, iw, img_h, ctx)]
        parts.append(RenderedBlock(lines=[f"{BOLD}{FG_HEADER}{truncate_ansi(title, iw)}{RESET}"]))
        if subtitle:
            parts.append(RenderedBlock(lines=[f"{FG_MUTED}{truncate_ansi(subtitle, iw)}{RESET}"]))
        if isinstance(badge, ElementNode):
            parts.append(render_node(badge, ctx, iw))
        elif isinstance(badge, str) and badge:
            parts.append(RenderedBlock(lines=[f"{BG_INFO} {truncate_ansi(badge, iw - 2)} {RESET}"]))
        focused = False
        if isinstance(action, ActionValue):
            fid = ctx.next_id("imgcard")
            focused = ctx.is_focused(fid)
            hint = f"{BG_FOCUS if focused else FG_ACCENT}[ ▸ Open Details ]{RESET}"
            parts.append(
                RenderedBlock(
                    lines=[hint],
                    focusables=[Focusable(id=fid, kind="button", label=title or "Open", doc_row=0, doc_col=0, width=16, action=action)],
                )
            )
        return _wrap_box(_compose_vertical(parts, gap_lines=0), w, focused=focused)

    if t == "Image":
        a0 = str(_arg(node, 0, "alt", ""))
        a1 = str(_arg(node, 1, "src", ""))
        # Support both Image(alt, src) per OpenUI spec and Image(url, alt) gracefully
        if a0.startswith(("http://", "https://", "demo://")) and not a1.startswith(("http://", "https://", "demo://")):
            src, alt = a0, a1
        else:
            alt, src = a0, a1
        return _render_image_area(src, alt, w, 7 if w < 42 else 10, ctx)

    if t == "ImageBlock":
        src = str(_arg(node, 0, "src", ""))
        alt = str(_arg(node, 1, "alt", ""))
        return _render_image_area(src, alt, w, 7 if w < 42 else 10, ctx)

    if t == "ImageGallery":
        imgs = _arg(node, 0, "images", [])
        if not isinstance(imgs, list) or not imgs:
            return RenderedBlock()
        cols = min(3, len(imgs)) if w >= 72 else 1
        cw = max(16, (w - (cols - 1) * 2) // cols)
        row_blks = []
        for i in range(0, len(imgs), cols):
            chunk = imgs[i : i + cols]
            cblks = []
            for item in chunk:
                if isinstance(item, dict):
                    src = str(item.get("src", ""))
                    alt = str(item.get("alt") or item.get("details") or "")
                    ib = _render_image_area(src, alt, cw, 7, ctx)
                    cap = RenderedBlock(lines=[f"{FG_MUTED}{truncate_ansi(alt, cw)}{RESET}"]) if alt else RenderedBlock()
                    cblks.append(_compose_vertical([ib, cap]))
            if cblks:
                row_blks.append(_compose_horizontal(cblks, [cw] * len(cblks), gap=2))
        return _compose_vertical(row_blks, gap_lines=1)

    if t == "Sources":
        srcs = _arg(node, 0, "sources", ctx.sources)
        if not isinstance(srcs, list) or not srcs:
            return RenderedBlock()
        lines = [f"{FG_MUTED}Sources:{RESET}"]
        for idx, s in enumerate(srcs, 1):
            if isinstance(s, dict):
                title = s.get("title") or s.get("sourceName") or s.get("url") or "source"
                url = s.get("url") or ""
                lines.append(truncate_ansi(f"  {FG_CYAN}[{idx}]{RESET} {FG_TEXT}{title}{RESET} {FG_MUTED}{url}{RESET}", w))
        return RenderedBlock(lines=lines)

    # ── Charts ──
    if t in ("BarChart", "BarChartCondensed", "MiniBarChart"):
        labels = _arg(node, 0, "labels", [])
        series = _extract_chart_series(_arg(node, 1, "series", []))
        h = 4 if t == "MiniBarChart" else 7
        return RenderedBlock(lines=render_bar_chart(labels if isinstance(labels, list) else [], series, w, height=h))

    if t in ("LineChart", "LineChartCondensed", "Sparkline", "MiniLineChart"):
        labels = _arg(node, 0, "labels", [])
        series = _extract_chart_series(_arg(node, 1, "series", []))
        return RenderedBlock(lines=render_line_or_area_chart(labels if isinstance(labels, list) else [], series, w, fill_area=False))

    if t in ("AreaChart", "AreaChartCondensed", "MiniAreaChart"):
        labels = _arg(node, 0, "labels", [])
        series = _extract_chart_series(_arg(node, 1, "series", []))
        return RenderedBlock(lines=render_line_or_area_chart(labels if isinstance(labels, list) else [], series, w, fill_area=True))

    if t == "HorizontalBarChart":
        labels = _arg(node, 0, "labels", [])
        series = _extract_chart_series(_arg(node, 1, "series", []))
        return RenderedBlock(lines=render_horizontal_bar_chart(labels if isinstance(labels, list) else [], series, w))

    if t == "FunnelChart":
        labels = _arg(node, 0, "labels", [])
        raw_vals = _arg(node, 1, "values", [])
        return RenderedBlock(lines=render_funnel_chart(labels if isinstance(labels, list) else [], raw_vals if isinstance(raw_vals, list) else [], w))

    if t == "RadarChart":
        labels = _arg(node, 0, "labels", [])
        series = _extract_chart_series(_arg(node, 1, "series", []))
        return RenderedBlock(lines=render_radar_chart(labels if isinstance(labels, list) else [], series, w))

    if t in ("PieChart", "RadialChart", "SingleStackedBarChart", "SegmentedBar"):
        a0 = _arg(node, 0)
        a1 = _arg(node, 1)
        slices: list[tuple[str, float]] = []
        if isinstance(a0, list) and a0 and isinstance(a0[0], ElementNode) and a0[0].type_name == "Slice":
            for sl in a0:
                if isinstance(sl, ElementNode):
                    slices.append((str(_arg(sl, 0, "category", "")), float(_arg(sl, 1, "value", 0) or 0)))
        elif isinstance(a0, list) and isinstance(a1, list):
            for lbl, val in zip(a0, a1):
                slices.append((str(lbl), float(val) if isinstance(val, (int, float)) else 0.0))
        return RenderedBlock(lines=render_1d_chart(slices, w))

    if t in ("Flow", "Diagram"):
        return RenderedBlock(lines=render_flow_diagram(node.ordered_args, w))

    if t == "CandlestickChart":
        labels = _arg(node, 0, "labels", [])
        candles = _arg(node, 1, "candles", [])
        return RenderedBlock(lines=render_candlestick_chart(labels if isinstance(labels, list) else [], candles if isinstance(candles, list) else [], w))

    if t == "TodoList":
        items = _arg(node, 0, "items", [])
        if not isinstance(items, list):
            return RenderedBlock()
        tid = ctx.next_id("todo")
        blks = []
        for idx, it in enumerate(items):
            if isinstance(it, ElementNode) and it.type_name == "TodoItem":
                lbl = str(_arg(it, 0, "text", _arg(it, 0, "label", "")))
                def_done = _arg(it, 1, "done", False) is True
                skey = f"__todo_{node.statement_id or tid}_{idx}"
                done = ctx.state.get(skey, def_done) is True
            elif isinstance(it, dict):
                lbl = str(it.get("text") or it.get("label") or "")
                skey = f"__todo_{node.statement_id or tid}_{idx}"
                done = ctx.state.get(skey, bool(it.get("done"))) is True
            else:
                lbl = str(it)
                skey = f"__todo_{node.statement_id or tid}_{idx}"
                done = ctx.state.get(skey, False) is True
            fid = f"{tid}_{idx}"
            focused = ctx.is_focused(fid)
            box = "[✓]" if done else "[ ]"
            bst = f"{BG_FOCUS}{BOLD}" if focused else (FG_GREEN if done else FG_CYAN)
            tst = f"{DIM}{FG_MUTED}" if done else FG_TEXT
            blks.append(
                RenderedBlock(
                    lines=[f"{bst}{box}{RESET} {tst}{truncate_ansi(lbl, max(8, w - 5))}{RESET}"],
                    focusables=[
                        Focusable(
                            id=fid,
                            kind="checkbox",
                            label=lbl,
                            name=skey,
                            state_key=skey,
                            binding_var=skey,
                            checked=done,
                            doc_row=0,
                            doc_col=0,
                            width=visible_len(box) + 1 + visible_len(lbl),
                        )
                    ],
                )
            )
        return _compose_vertical(blks, gap_lines=0)

    if t == "ScatterChart":
        raw_ser = _arg(node, 0, "series", [])
        s_list: list[tuple[str, list[tuple[float, float]]]] = []
        if isinstance(raw_ser, list):
            for ss in raw_ser:
                if isinstance(ss, ElementNode):
                    sname = str(_arg(ss, 0, "name", "Series"))
                    pts_raw = _arg(ss, 1, "points", [])
                    pts = []
                    if isinstance(pts_raw, list):
                        for p in pts_raw:
                            if isinstance(p, ElementNode):
                                pts.append((float(_arg(p, 0, "x", 0) or 0), float(_arg(p, 1, "y", 0) or 0)))
                            elif isinstance(p, dict):
                                pts.append((float(p.get("x", 0)), float(p.get("y", 0))))
                    s_list.append((sname, pts))
        return RenderedBlock(lines=render_scatter_chart(s_list, w))

    # ── Data Display & Card Blocks ──
    if t == "Table":
        return _render_table(node, ctx, w)

    if t == "EditableTable":
        tname = str(_arg(node, 0, "name", "table"))
        cols_def = _arg(node, 1, "columns", [])
        data_rows = _arg(node, 2, "data", [])
        if not isinstance(cols_def, list) or not isinstance(data_rows, list):
            return RenderedBlock(lines=[f"{FG_MUTED}(empty editable table){RESET}"])
        headers = [str(c.get("header") or c.get("key") or "") for c in cols_def if isinstance(c, dict)]
        focs: list[Focusable] = []
        lines = [f"{BOLD}{FG_HEADER}Editable Table: {tname}{RESET}"]
        for ri, row in enumerate(data_rows):
            if not isinstance(row, dict):
                continue
            rid = str(row.get("id", ri))
            vals = row.get("values") or []
            row_parts: list[str] = [f"{FG_MUTED}{rid}:{RESET} "]
            x = visible_len(rid) + 2
            for ci, hdr in enumerate(headers):
                key = f"{tname}.{rid}.{ci}"
                cur_val = ctx.state.get(f"__et_{key}", vals[ci] if ci < len(vals) else "")
                fid = ctx.next_id("et")
                focused = ctx.is_focused(fid)
                pill = f"[{hdr}: {cur_val}]"
                st = BG_FOCUS if focused else FG_YELLOW
                row_parts.append(f"{st}{pill}{RESET}  ")
                focs.append(
                    Focusable(
                        id=fid,
                        kind="input",
                        label=f"{rid} · {hdr}",
                        name=key,
                        state_key=f"__et_{key}",
                        value=cur_val,
                        doc_row=len(lines),
                        doc_col=x,
                        width=visible_len(pill),
                    )
                )
                x += visible_len(pill) + 2
            lines.append("".join(row_parts))
        return RenderedBlock(lines=lines, focusables=focs)

    if t in ("Tag", "Badge", "IconTag"):
        text = str(_arg(node, 0, "text", ""))
        icon = _arg(node, 1, "icon") if t in ("Tag", "IconTag") else None
        variant = str(_arg(node, 3, "variant", _arg(node, 1, "color", "neutral")) if t in ("Tag", "IconTag") else _arg(node, 1, "variant", "neutral"))
        st = _BADGE_STYLE.get(variant, BG_NEUTRAL)
        prefix = (_icon_glyph(icon) + " ") if icon else ""
        pill = f" {prefix}{text} "
        return RenderedBlock(lines=[f"{st}{BOLD}{pill}{RESET}"])

    if t == "TagBlock":
        tags = _arg(node, 0, "tags", [])
        if not isinstance(tags, list):
            return RenderedBlock()
        return _compose_horizontal([render_node(tg, ctx, w) for tg in tags], gap=1)

    if t == "Icon":
        return RenderedBlock(lines=[f"{FG_ACCENT}{_icon_glyph(_arg(node, 0, 'name', ''))}{RESET}"])

    if t in ("Metric", "Stat"):
        label = str(_arg(node, 0, "label", ""))
        val = _arg(node, 1, "value", "")
        delta = _arg(node, 2, "delta")
        trend = _arg(node, 3, "trend")
        iw = max(8, w - 4)
        lines = [
            f"{FG_SUBTITLE}{truncate_ansi(label, iw)}{RESET}",
            f"{BOLD}{FG_HEADER}{truncate_ansi(str(val), iw)}{RESET}",
        ]
        if delta is not None and str(delta) != "":
            arr = "▲ " if trend == "up" else ("▼ " if trend == "down" else "")
            dcol = FG_GREEN if trend == "up" else (FG_RED if trend == "down" else FG_MUTED)
            lines.append(f"{dcol}{truncate_ansi(arr + str(delta), iw)}{RESET}")
        return _wrap_box(RenderedBlock(lines=lines), w)

    if t in ("Progress", "ProgressBar"):
        label = str(_arg(node, 0, "label", "Progress"))
        val = float(_arg(node, 1, "value", 0) or 0)
        max_v = float(_arg(node, 2, "max", 100) or 100)
        max_v = max(1e-9, max_v)
        ratio = max(0.0, min(1.0, val / max_v))
        pct = f"{int(round(ratio * 100)):3d}%"
        bw = max(10, min(40, w - 2))
        fill = int(round(ratio * bw))
        return RenderedBlock(
            lines=[
                f"{FG_SUBTITLE}{label}{RESET}  {BOLD}{FG_HEADER}{pct}{RESET}",
                f"{FG_HEADER}{'█' * fill}{FG_BORDER}{'░' * (bw - fill)}{RESET}",
            ]
        )

    if t == "EntityList":
        rows = _arg(node, 0, "rows", [])
        header = _arg(node, 2, "header")
        footer = _arg(node, 3, "footer")
        lines = []
        if isinstance(header, dict):
            lines.append(f"{BOLD}{FG_HEADER}{pad_ansi(str(header.get('left', '')), w // 2)}{RESET}  {BOLD}{FG_TEXT}{header.get('right', '')}{RESET}")
            lines.append(f"{FG_BORDER}{'─' * w}{RESET}")
        if isinstance(rows, list):
            for r in rows:
                if isinstance(r, dict):
                    l = str(r.get("left", ""))
                    rv = str(r.get("right", ""))
                    lw = max(8, w - visible_len(rv) - 2)
                    lines.append(f"{FG_SUBTITLE}{pad_ansi(truncate_ansi(l, lw), lw)}{RESET}  {FG_TEXT}{rv}{RESET}")
        if isinstance(footer, dict):
            lines.append(f"{FG_BORDER}{'─' * w}{RESET}")
            lines.append(f"{BOLD}{FG_MUTED}{pad_ansi(str(footer.get('left', '')), w // 2)}{RESET}  {BOLD}{FG_GREEN}{footer.get('right', '')}{RESET}")
        return RenderedBlock(lines=lines)

    if t in ("List", "ListBlock"):
        items = _arg(node, 0, "items", [])
        variant = str(_arg(node, 1, "variant", "bullet"))
        if not isinstance(items, list):
            return RenderedBlock()
        blks = []
        for idx, it in enumerate(items):
            if isinstance(it, ElementNode) and it.type_name == "ListItem":
                title = format_unicode_math(str(_arg(it, 0, "title", "")))
                sub = _arg(it, 1, "subtitle")
                act_lbl = _arg(it, 3, "actionLabel")
                action = _arg(it, 4, "action")
                marker = f"{idx + 1}. " if variant == "number" else "• "
                fid = ctx.next_id("listitem")
                focused = ctx.is_focused(fid)
                lbl_full = title + (f"  [{act_lbl}]" if act_lbl else "")
                if isinstance(action, ActionValue):
                    st = f"{BG_FOCUS}{BOLD}" if focused else f"{FG_CYAN}{BOLD}"
                    line = f"{FG_ACCENT}{marker}{RESET}{st}{truncate_ansi(lbl_full, max(8, w - len(marker)))}{RESET}"
                    focs = [
                        Focusable(
                            id=fid,
                            kind="button",
                            label=title,
                            doc_row=0,
                            doc_col=len(marker),
                            width=visible_len(lbl_full),
                            action=action,
                            form_name=ctx.form_name,
                        )
                    ]
                else:
                    line = f"{FG_ACCENT}{marker}{RESET}{FG_TEXT}{truncate_ansi(lbl_full, max(8, w - len(marker)))}{RESET}"
                    focs = []
                ilines = [line]
                if sub:
                    for sl in wrap_plain(format_unicode_math(str(sub)), max(8, w - len(marker))):
                        ilines.append((" " * len(marker)) + f"{FG_MUTED}{sl}{RESET}")
                blks.append(RenderedBlock(lines=ilines, focusables=focs))
            else:
                marker = f"{idx + 1}. " if variant == "number" else "• "
                wrapped = wrap_plain(format_unicode_math(str(it)), max(6, w - len(marker)))
                ilines = [
                    (f"{FG_ACCENT}{marker}{RESET}" if wi == 0 else (" " * len(marker))) + f"{FG_TEXT}{wl}{RESET}"
                    for wi, wl in enumerate(wrapped)
                ]
                blks.append(RenderedBlock(lines=ilines))
        return _compose_vertical(blks, gap_lines=0)

    if t == "FollowUpBlock":
        items = _arg(node, 0, "items", [])
        if not isinstance(items, list):
            return RenderedBlock()
        blks = []
        for it in items:
            if isinstance(it, ElementNode) and it.type_name == "FollowUpItem":
                txt = str(_arg(it, 0, "text", ""))
                action = _arg(it, 1, "action")
                fid = ctx.next_id("followup")
                focused = ctx.is_focused(fid)
                pill = f"[ ↳ {txt} ]"
                st = f"{BG_FOCUS}{BOLD}" if focused else f"{FG_CYAN}"
                blks.append(
                    RenderedBlock(
                        lines=[f"{st}{pill}{RESET}"],
                        focusables=[
                            Focusable(
                                id=fid,
                                kind="button",
                                label=txt,
                                action=action if isinstance(action, ActionValue) else ActionValue(steps=[ActionStep(type="ToAssistant", message=txt)]),
                                doc_row=0,
                                doc_col=0,
                                width=visible_len(pill),
                            )
                        ],
                    )
                )
        return _compose_vertical(blks, gap_lines=0)

    # Rich Card Blocks (VisualCardBlock, CompositeCardBlock, OverviewCardBlock, ContextCardBlock, SnippetCardBlock)
    if t == "VisualCardBlock":
        items = _arg(node, 0, "items", [])
        block_act = _arg(node, 3, "action")

        def _render_vis(it: Any, cw: int, ba: Any) -> RenderedBlock:
            if not isinstance(it, ElementNode):
                return RenderedBlock()
            item_id = str(_arg(it, 0, "id", ""))
            img_node = _arg(it, 1, "image")
            body = _arg(it, 2, "body")
            tag = _arg(it, 3, "tag")
            iw = max(10, cw - 4)
            parts = []
            if isinstance(img_node, ElementNode):
                parts.append(render_node(img_node, ctx, iw))
            if body:
                parts.append(_render_inline_card_atom(body, ctx, iw))
            if isinstance(tag, ElementNode):
                parts.append(render_node(tag, ctx, iw))
            fid = ctx.next_id("vcard")
            focused = ctx.is_focused(fid)
            if isinstance(ba, ActionValue) and ba.steps and ba.steps[0].type == "Custom" and ba.steps[0].name == "DrillDown":
                base_st = ba.steps[0]
                base_q = str(base_st.ordered_args[1]) if len(base_st.ordered_args) > 1 else "detail"
                q = f"{base_q}:{item_id}" if item_id and ":" not in base_q else base_q
                act = ActionValue(steps=[ActionStep(type="Custom", name="DrillDown", ordered_args=[item_id or "Item", q, item_id])])
            elif isinstance(ba, ActionValue):
                act = ba
            else:
                act = ActionValue(steps=[ActionStep(type="ToAssistant", message=f"Inspect {item_id or 'item'}", context={"item_id": item_id})])
            hint = f"{BG_FOCUS if focused else FG_CYAN}[ ▸ Open Details ]{RESET}"
            parts.append(RenderedBlock(lines=[hint], focusables=[Focusable(id=fid, kind="button", label=item_id or "Open", doc_row=0, doc_col=0, width=16, action=act, drill_payload={"id": item_id})]))
            return _wrap_box(_compose_vertical(parts, gap_lines=0), cw, focused=focused)

        return _render_card_block(items if isinstance(items, list) else [], _render_vis, block_act, ctx, w)

    if t == "CompositeCardBlock":
        items = _arg(node, 0, "items", [])
        block_act = _arg(node, 3, "action")

        def _render_comp(it: Any, cw: int, ba: Any) -> RenderedBlock:
            if not isinstance(it, ElementNode):
                return RenderedBlock()
            item_id = str(_arg(it, 0, "id", ""))
            hdr = _arg(it, 1, "header")
            body = _arg(it, 2, "body", [])
            footer = _arg(it, 3, "footer")
            iw = max(10, cw - 4)
            parts = []
            if hdr is not None:
                parts.append(_render_inline_card_atom(hdr, ctx, iw))
            if isinstance(body, list):
                for b in body:
                    parts.append(_render_inline_card_atom(b, ctx, iw))
            if isinstance(footer, dict):
                if footer.get("price") is not None:
                    parts.append(_render_inline_card_atom(footer["price"], ctx, iw))
                if isinstance(footer.get("button"), ElementNode):
                    parts.append(render_node(footer["button"], ctx, iw))
            elif ba is not None:
                fid = ctx.next_id("ccard")
                focused = ctx.is_focused(fid)
                parts.append(RenderedBlock(lines=[f"{BG_FOCUS if focused else FG_CYAN}[ ▸ Open Details ]{RESET}"], focusables=[Focusable(id=fid, kind="button", label=item_id or "Open", doc_row=0, doc_col=0, width=16, action=ba)]))
                return _wrap_box(_compose_vertical(parts, gap_lines=0), cw, focused=focused)
            return _wrap_box(_compose_vertical(parts, gap_lines=0), cw)

        return _render_card_block(items if isinstance(items, list) else [], _render_comp, block_act, ctx, w)

    if t == "OverviewCardBlock":
        items = _arg(node, 0, "items", [])
        block_act = _arg(node, 3, "action")

        def _render_ov(it: Any, cw: int, ba: Any) -> RenderedBlock:
            if not isinstance(it, ElementNode):
                return RenderedBlock()
            iw = max(10, cw - 4)
            parts = [_render_inline_card_atom(_arg(it, 1, "top"), ctx, iw)]
            bot = _arg(it, 2, "bottom")
            if bot is not None:
                parts.append(_render_inline_card_atom(bot, ctx, iw))
            return _wrap_box(_compose_vertical(parts), cw)

        return _render_card_block(items if isinstance(items, list) else [], _render_ov, block_act, ctx, w)

    if t == "ContextCardBlock":
        items = _arg(node, 0, "items", [])
        block_act = _arg(node, 3, "action")

        def _render_ctx_card(it: Any, cw: int, ba: Any) -> RenderedBlock:
            if not isinstance(it, ElementNode):
                return RenderedBlock()
            iw = max(10, cw - 4)
            title = _arg(it, 1, "title", "")
            body = _arg(it, 2, "body", "")
            parts = [render_node(title, ctx, iw) if isinstance(title, ElementNode) else RenderedBlock(lines=[f"{BOLD}{FG_HEADER}{truncate_ansi(str(title), iw)}{RESET}"])]
            if body:
                parts.append(RenderedBlock(lines=render_markdown(str(body), iw)))
            return _wrap_box(_compose_vertical(parts, gap_lines=0), cw)

        return _render_card_block(items if isinstance(items, list) else [], _render_ctx_card, block_act, ctx, w)

    if t == "SnippetCardBlock":
        items = _arg(node, 0, "items", [])
        block_act = _arg(node, 3, "action")

        def _render_snip(it: Any, cw: int, ba: Any) -> RenderedBlock:
            if not isinstance(it, ElementNode):
                return RenderedBlock()
            iw = max(10, cw - 4)
            lhs = _render_inline_card_atom(_arg(it, 1, "lhs"), ctx, iw // 2)
            rhs_node = _arg(it, 2, "rhs")
            if rhs_node is not None:
                rhs = _render_inline_card_atom(rhs_node, ctx, iw // 2)
                return _wrap_box(_compose_horizontal([lhs, rhs], gap=2), cw)
            return _wrap_box(lhs, cw)

        return _render_card_block(items if isinstance(items, list) else [], _render_snip, block_act, ctx, w)

    if t in ("Text", "BoldText", "IconText", "ImageText", "ImageTextLarge", "MetricIndicatorInline", "MetricIndicatorWithStrikethrough"):
        return _render_inline_card_atom(node, ctx, w)

    # ── Interactive Buttons & Inputs ──
    if t in ("Button", "IconButton"):
        if t == "IconButton":
            icon = _icon_glyph(_arg(node, 0, "icon", ""))
            label = str(_arg(node, 1, "label", icon))
            action = _arg(node, 2, "action")
            variant = str(_arg(node, 3, "variant", "secondary"))
            btype = "normal"
            pill = f"[ {icon} {label} ]"
        else:
            label = str(_arg(node, 0, "label", "Button"))
            action = _arg(node, 1, "action")
            variant = str(_arg(node, 2, "variant", "primary"))
            btype = str(_arg(node, 3, "type", "normal"))
            pill = f"[ ▸ {label} ]"
        fid = ctx.next_id("btn")
        focused = ctx.is_focused(fid)
        if focused:
            st = f"{BG_FOCUS}{BOLD}"
        elif btype == "destructive":
            st = f"{BG_DANGER}{BOLD}"
        elif variant == "primary":
            st = f"{FG_HEADER}{BOLD}"
        else:
            st = f"{FG_SUBTITLE}"
        return RenderedBlock(
            lines=[f"{st}{pill}{RESET}"],
            focusables=[
                Focusable(
                    id=fid,
                    kind="button",
                    label=label,
                    action=action if isinstance(action, ActionValue) else ActionValue(steps=[ActionStep(type="ToAssistant", message=label)]),
                    doc_row=0,
                    doc_col=0,
                    width=visible_len(pill),
                    form_name=ctx.form_name,
                )
            ],
        )

    if t == "Buttons":
        btns = _arg(node, 0, "buttons", [])
        direction = str(_arg(node, 1, "direction", "row"))
        if not isinstance(btns, list):
            return RenderedBlock()
        blks = [render_node(b, ctx, w) for b in btns if b is not None]
        return _compose_vertical(blks, gap_lines=1) if direction == "column" else _compose_horizontal(blks, gap=2)

    if t in ("Input", "TextArea", "DatePicker"):
        name = str(_arg(node, 0, "name", "input"))
        if t == "DatePicker":
            placeholder = str(_arg(node, 1, "placeholder", "YYYY-MM-DD"))
            rules = _arg(node, 2, "rules")
            bvar = _binding(node, 3, "value")
            cur_val = ctx.get_field_value(name, bvar, _arg(node, 3, "value"))
            itype = "date"
        elif t == "TextArea":
            placeholder = str(_arg(node, 1, "placeholder", "Enter text..."))
            rules = _arg(node, 2, "rules")
            bvar = _binding(node, 3, "value")
            cur_val = ctx.get_field_value(name, bvar, _arg(node, 3, "value"))
            itype = "textarea"
        else:
            placeholder = str(_arg(node, 1, "placeholder", "Enter text..."))
            itype = str(_arg(node, 2, "type", "text"))
            rules = _arg(node, 3, "rules")
            bvar = _binding(node, 4, "value")
            # Also support fixtures Input(name, placeholder, value, rules)
            if not isinstance(itype, str) or itype not in ("text", "email", "number", "url", "password"):
                bvar = _binding(node, 2, "value")
                cur_val = ctx.get_field_value(name, bvar, _arg(node, 2))
                rules = _arg(node, 3)
                itype = "text"
            else:
                cur_val = ctx.get_field_value(name, bvar, _arg(node, 4, "value"))

        ctx.register_field(name, "input", cur_val, rules, bvar)
        is_empty = cur_val is None or cur_val == ""
        shown = placeholder if is_empty else ("•" * len(str(cur_val)) if itype == "password" else str(cur_val))
        iw = max(18, min(32, w - 4))
        fid = ctx.next_id("input")
        focused = ctx.is_focused(fid)
        box = f"[ {pad_ansi(truncate_ansi(shown, iw), iw)} ]"
        st = f"{BG_FOCUS}{BOLD}" if focused else (FG_MUTED if is_empty else FG_TEXT)
        lines = [f"{st}{box}{RESET}"]
        err = ctx.validation_errors.get(name)
        if err:
            lines.append(f"  {FG_RED}! {err}{RESET}")
        return RenderedBlock(
            lines=lines,
            focusables=[
                Focusable(
                    id=fid,
                    kind="input",
                    label=name,
                    name=name,
                    value=cur_val,
                    rules=rules if isinstance(rules, dict) else None,
                    binding_var=bvar,
                    form_name=ctx.form_name,
                    doc_row=0,
                    doc_col=0,
                    width=visible_len(box),
                )
            ],
        )

    if t in ("Checkbox", "Toggle"):
        name = str(_arg(node, 0, "name", "check"))
        label = str(_arg(node, 1, "label", name))
        default_chk = _arg(node, 2, "checked", False) is True
        bvar = _binding(node, 3, "value")
        cur = ctx.get_field_value(name, bvar, _arg(node, 3, "value", default_chk))
        checked = cur is True
        ctx.register_field(name, "checkbox", checked, None, bvar)
        fid = ctx.next_id("chk")
        focused = ctx.is_focused(fid)
        box = ("[● ON ]" if checked else "[○ OFF]") if t == "Toggle" else ("[✓]" if checked else "[ ]")
        bst = f"{BG_FOCUS}{BOLD}" if focused else (FG_GREEN if checked else FG_SUBTITLE)
        return RenderedBlock(
            lines=[f"{bst}{box}{RESET} {FG_TEXT}{label}{RESET}"],
            focusables=[
                Focusable(
                    id=fid,
                    kind="checkbox",
                    label=label,
                    name=name,
                    checked=checked,
                    binding_var=bvar,
                    form_name=ctx.form_name,
                    doc_row=0,
                    doc_col=0,
                    width=visible_len(box) + 1 + visible_len(label),
                )
            ],
        )

    if t in ("CheckBoxGroup", "SwitchGroup", "ToggleGroup"):
        gname = str(_arg(node, 0, "name", "group"))
        items = _arg(node, 1, "items", [])
        bvar = _binding(node, 3, "value")
        cur_map = ctx.get_field_value(gname, bvar, _arg(node, 3, "value", {}))
        if not isinstance(cur_map, dict):
            cur_map = {}
        ctx.register_field(gname, "checkbox_group", cur_map, _arg(node, 2, "rules"), bvar)
        blks = []
        if isinstance(items, list):
            for it in items:
                if isinstance(it, ElementNode):
                    lbl = str(_arg(it, 0, "label", ""))
                    iname = str(_arg(it, 2, "name", lbl))
                    def_v = _arg(it, 3, "defaultChecked", False) is True
                    checked = cur_map.get(iname, def_v) is True
                    fid = ctx.next_id("chkgrp")
                    focused = ctx.is_focused(fid)
                    box = ("[●]" if checked else "[○]") if t == "SwitchGroup" else ("[✓]" if checked else "[ ]")
                    bst = BG_FOCUS if focused else (BG_SUCCESS if checked else FG_CYAN)
                    blks.append(
                        RenderedBlock(
                            lines=[f"{bst}{box}{RESET} {FG_TEXT}{lbl}{RESET}"],
                            focusables=[
                                Focusable(
                                    id=fid,
                                    kind="checkbox_group_item",
                                    label=lbl,
                                    name=gname,
                                    item_name=iname,
                                    checked=checked,
                                    binding_var=bvar,
                                    form_name=ctx.form_name,
                                    doc_row=0,
                                    doc_col=0,
                                    width=visible_len(box) + 1 + visible_len(lbl),
                                )
                            ],
                        )
                    )
        return _compose_vertical(blks, gap_lines=0)

    if t == "RadioGroup":
        gname = str(_arg(node, 0, "name", "radio"))
        items = _arg(node, 1, "items", [])
        bvar = _binding(node, 3, "value")
        cur_val = ctx.get_field_value(gname, bvar, _arg(node, 3, "value"))
        ctx.register_field(gname, "radio", cur_val, _arg(node, 2, "rules"), bvar)
        blks = []
        if isinstance(items, list):
            for it in items:
                if isinstance(it, ElementNode):
                    val = str(_arg(it, 0, "value", ""))
                    lbl = str(_arg(it, 1, "label", val))
                    selected = str(cur_val) == val
                    fid = ctx.next_id("radio")
                    focused = ctx.is_focused(fid)
                    dot = "(●)" if selected else "( )"
                    st = BG_FOCUS if focused else (FG_GREEN if selected else FG_CYAN)
                    blks.append(
                        RenderedBlock(
                            lines=[f"{st}{dot}{RESET} {FG_TEXT}{lbl}{RESET}"],
                            focusables=[
                                Focusable(
                                    id=fid,
                                    kind="radio",
                                    label=lbl,
                                    name=gname,
                                    value=val,
                                    checked=selected,
                                    binding_var=bvar,
                                    form_name=ctx.form_name,
                                    doc_row=0,
                                    doc_col=0,
                                    width=len(dot) + 1 + visible_len(lbl),
                                )
                            ],
                        )
                    )
        return _compose_vertical(blks, gap_lines=0)

    if t in ("Chips", "OptionCards"):
        gname = str(_arg(node, 0, "name", "chips"))
        ctype = str(_arg(node, 1, "type", "single"))
        items = _arg(node, 2, "items", [])
        rules = _arg(node, 3, "rules")
        cur_val = ctx.get_field_value(gname, None, _arg(node, 4, "defaultValue"))
        ctx.register_field(gname, "chips", cur_val, rules, None)
        multi = ctype == "multiple"
        selected_set = set(cur_val) if isinstance(cur_val, list) else ({str(cur_val)} if cur_val is not None else set())
        blks = []
        if isinstance(items, list):
            for it in items:
                if isinstance(it, ElementNode):
                    val = str(_arg(it, 0, "value", ""))
                    lbl = str(_arg(it, 1, "label", _arg(it, 1, "title", val)))
                    sel = val in selected_set
                    fid = ctx.next_id("chip")
                    focused = ctx.is_focused(fid)
                    pill = f"[✓ {lbl}]" if sel else f"[  {lbl}]"
                    st = BG_FOCUS if focused else (BG_SUCCESS if sel else FG_CYAN)
                    blks.append(
                        RenderedBlock(
                            lines=[f"{st}{pill}{RESET}"],
                            focusables=[
                                Focusable(
                                    id=fid,
                                    kind="chip",
                                    label=lbl,
                                    name=gname,
                                    value=val,
                                    multi=multi,
                                    checked=sel,
                                    form_name=ctx.form_name,
                                    doc_row=0,
                                    doc_col=0,
                                    width=visible_len(pill),
                                )
                            ],
                        )
                    )
        return _compose_horizontal(blks, gap=1)

    if t == "Select":
        name = str(_arg(node, 0, "name", "select"))
        items = _arg(node, 1, "items", [])
        placeholder = str(_arg(node, 2, "placeholder", "Choose..."))
        rules = _arg(node, 3, "rules")
        bvar = _binding(node, 4, "value")
        cur_val = ctx.get_field_value(name, bvar, _arg(node, 4, "value"))
        # Support fixtures Select(name, items, value)
        if not isinstance(placeholder, str) or placeholder not in ("Choose...",) and isinstance(_arg(node, 2), BindingRef):
            bvar = _binding(node, 2, "value")
            cur_val = ctx.get_field_value(name, bvar, _arg(node, 2))
            placeholder = "Choose..."
        ctx.register_field(name, "select", cur_val, rules, bvar)
        options: list[dict[str, str]] = []
        cur_lbl: str | None = None
        if isinstance(items, list):
            for it in items:
                if isinstance(it, ElementNode) and it.type_name == "SelectItem":
                    ov = str(_arg(it, 0, "value", ""))
                    ol = str(_arg(it, 1, "label", ov))
                    options.append({"value": ov, "label": ol})
                    if cur_val is not None and str(cur_val) == ov:
                        cur_lbl = ol
        display = cur_lbl or (str(cur_val) if cur_val is not None else placeholder)
        fid = ctx.next_id("select")
        focused = ctx.is_focused(fid)
        pill = f"[ ▾ {display} ]"
        st = f"{BG_FOCUS}{BOLD}" if focused else (FG_TEXT if cur_lbl else FG_MUTED)
        return RenderedBlock(
            lines=[f"{st}{pill}{RESET}"],
            focusables=[
                Focusable(
                    id=fid,
                    kind="select",
                    label=name,
                    name=name,
                    options=options,
                    value=cur_val,
                    rules=rules if isinstance(rules, dict) else None,
                    binding_var=bvar,
                    form_name=ctx.form_name,
                    doc_row=0,
                    doc_col=0,
                    width=visible_len(pill),
                )
            ],
        )

    if t == "Slider":
        name = str(_arg(node, 0, "name", "slider"))
        min_v = float(_arg(node, 2, "min", 0) or 0)
        max_v = float(_arg(node, 3, "max", 100) or 100)
        step = float(_arg(node, 4, "step", 1) or 1)
        label = str(_arg(node, 6, "label", name))
        bvar = _binding(node, 8, "value")
        cur_raw = ctx.get_field_value(name, bvar, _arg(node, 8, "value", _arg(node, 5, "defaultValue", [min_v])))
        cur_num = float(cur_raw[0]) if isinstance(cur_raw, list) and cur_raw else float(cur_raw or min_v)
        ctx.register_field(name, "slider", [cur_num], _arg(node, 7, "rules"), bvar)
        ratio = max(0.0, min(1.0, (cur_num - min_v) / max(1e-9, max_v - min_v)))
        bw = 20
        pos = int(round(ratio * (bw - 1)))
        track = "─" * pos + "●" + "─" * (bw - 1 - pos)
        fid = ctx.next_id("slider")
        focused = ctx.is_focused(fid)
        st = f"{BG_FOCUS}{BOLD}" if focused else FG_CYAN
        line = f"{FG_SUBTITLE}{label}:{RESET} {st}[{track}]{RESET} {FG_GREEN}{cur_num:g}{RESET}"
        return RenderedBlock(
            lines=[line],
            focusables=[
                Focusable(
                    id=fid,
                    kind="slider",
                    label=label,
                    name=name,
                    value=[cur_num],
                    min_val=min_v,
                    max_val=max_v,
                    step=step,
                    binding_var=bvar,
                    form_name=ctx.form_name,
                    doc_row=0,
                    doc_col=visible_len(label) + 2,
                    width=bw + 2,
                )
            ],
        )

    if t == "Label":
        return RenderedBlock(lines=[f"{FG_SUBTITLE}{_arg(node, 0, 'text', '')}{RESET}"])

    if t == "Form":
        fname = str(_arg(node, 0, "name", "form"))
        a1 = _arg(node, 1)
        a2 = _arg(node, 2)
        prev = ctx.form_name
        ctx.form_name = fname
        blks = []
        if isinstance(a1, list):
            blks.append(_render_children(a1, ctx, w, "column", "m"))
        else:
            if isinstance(a2, list):
                blks.append(_render_children(a2, ctx, w, "column", "m"))
            if isinstance(a1, ElementNode):
                blks.append(render_node(a1, ctx, w))
        ctx.form_name = prev
        return _compose_vertical(blks, gap_lines=1)

    if t == "FormControl":
        lbl = str(_arg(node, 0, "label", ""))
        inp = _arg(node, 1, "input")
        hint = _arg(node, 2, "hint")
        blks = []
        if lbl:
            blks.append(RenderedBlock(lines=[f"{FG_SUBTITLE}{lbl}{RESET}"]))
        if inp is not None:
            blks.append(render_node(inp, ctx, w))
        if hint:
            blks.append(RenderedBlock(lines=[f"{FG_MUTED}{hint}{RESET}"]))
        return _compose_vertical(blks, gap_lines=0)

    if t in ("Skeleton", "DotMatrixLoader"):
        return RenderedBlock(lines=render_skeleton(str(_arg(node, 0, "label", "Loading...")), w))

    if t in ("Citation", "SourceFaviconImage"):
        title = str(_arg(node, 0, "title", _arg(node, 0, "domain", "Source")))
        return RenderedBlock(lines=render_citation(title, str(_arg(node, 1, "url", "")), w))

    if t in ("ToolCall", "ToolResult"):
        name = str(_arg(node, 0, "name", _arg(node, 0, "toolName", "tool")))
        status = str(_arg(node, 1, "status", _arg(node, 1, "result", "ok")))
        return RenderedBlock(lines=render_tool_status(name, status, w))

    if t == "Calendar":
        year = int(_arg(node, 0, "year", 2026) or 2026)
        month = int(_arg(node, 1, "month", 12) or 12)
        sel_day = int(_arg(node, 2, "selectedDay", 0) or 0)
        return RenderedBlock(lines=render_calendar(year, month, sel_day))

    # Graceful fallback for unknown / future components
    blks = [render_node(a, ctx, w) for a in node.ordered_args if a is not None]
    return _compose_vertical(blks, gap_lines=0)


def render_document(
    eval_res: EvaluationResult,
    width: int,
    form_state: dict[str, dict[str, dict[str, Any]]],
    page_fields: dict[str, dict[str, Any]],
    validation_errors: dict[str, str],
    image_manager: ImageManager | None = None,
    focused_id: str | None = None,
) -> tuple[RenderedBlock, RenderContext]:
    ctx = RenderContext(
        width=width,
        state=eval_res.state,
        form_state=form_state,
        page_fields=page_fields,
        validation_errors=validation_errors,
        image_manager=image_manager,
        focused_id=focused_id,
    )
    if eval_res.root is None:
        return RenderedBlock(lines=[f"{FG_MUTED}Waiting for OpenUI response...{RESET}"]), ctx
    blk = render_node(eval_res.root, ctx, width)
    blk.modals = ctx.modals
    return blk, ctx
