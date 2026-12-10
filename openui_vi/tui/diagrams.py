"""Box-drawing Flow / Tree / Graph Diagram renderer for OpenUI Lang."""

from __future__ import annotations

from typing import Any

from .ansi import (
    BOLD,
    FG_ACCENT,
    FG_BORDER,
    FG_CARD_BORDER,
    FG_HEADER,
    FG_MUTED,
    RESET,
    get_border_set,
    pad_ansi,
    truncate_ansi,
    visible_len,
)


def _parse_flow_args(args: list[Any]) -> tuple[list[tuple[str, str, str]], dict[str, str]]:
    """Parse Flow(edges, nodes?, direction?) into (edges, node_labels)."""
    raw_edges = args[0] if len(args) > 0 and isinstance(args[0], list) else []
    raw_nodes = args[1] if len(args) > 1 and isinstance(args[1], list) else []

    labels: dict[str, str] = {}
    for n in raw_nodes:
        if isinstance(n, list) and len(n) >= 2:
            labels[str(n[0])] = str(n[1])
        elif isinstance(n, dict):
            nid = str(n.get("id") or n.get("name") or "")
            if nid:
                labels[nid] = str(n.get("label") or nid)

    edges: list[tuple[str, str, str]] = []
    for e in raw_edges:
        if isinstance(e, list) and len(e) >= 2:
            src = str(e[0])
            dst = str(e[1])
            lbl = str(e[2]) if len(e) >= 3 and e[2] is not None else ""
            edges.append((src, dst, lbl))
            labels.setdefault(src, src)
            labels.setdefault(dst, dst)
        elif isinstance(e, dict):
            src = str(e.get("from") or e.get("src") or "")
            dst = str(e.get("to") or e.get("dst") or "")
            lbl = str(e.get("label") or "")
            if src and dst:
                edges.append((src, dst, lbl))
                labels.setdefault(src, src)
                labels.setdefault(dst, dst)
    return edges, labels


def _node_box(label: str, box_w: int) -> list[str]:
    bs = get_border_set()
    iw = max(4, box_w - 4)
    txt = pad_ansi(truncate_ansi(label, iw), iw)
    return [
        f"{FG_CARD_BORDER}{bs.tl}{bs.h * (box_w - 2)}{bs.tr}{RESET}",
        f"{FG_CARD_BORDER}{bs.v}{RESET} {BOLD}{FG_HEADER}{txt}{RESET} {FG_CARD_BORDER}{bs.v}{RESET}",
        f"{FG_CARD_BORDER}{bs.bl}{bs.h * (box_w - 2)}{bs.br}{RESET}",
    ]


def _render_connector_col(
    total_rows: int,
    arrow_w: int,
    col_edges: list[tuple[str, str, str]],
    src_mid_of: dict[str, int],
    dst_mid_of: dict[str, int],
) -> list[str]:
    """Render orthogonal box-drawing connectors with labeled arrows between adjacent layers."""
    if not col_edges or arrow_w < 4:
        return [" " * arrow_w for _ in range(total_rows)]

    # Track per-row (char_or_styled, is_arrow_line)
    # Build a clean 2D character grid + ANSI overlay for labels
    grid: list[list[str]] = [[" " for _ in range(arrow_w)] for _ in range(total_rows)]
    label_overlays: dict[int, tuple[int, str]] = {}

    # Group edges by source row to detect fan-out
    by_src: dict[int, list[tuple[int, str]]] = {}
    for s, d, lbl in col_edges:
        sr = src_mid_of.get(s)
        dr = dst_mid_of.get(d)
        if sr is None or dr is None:
            continue
        by_src.setdefault(sr, []).append((dr, lbl))

    trunk_x = max(1, min(3, arrow_w // 4))

    for sr, targets in by_src.items():
        targets_sorted = sorted(targets, key=lambda t: t[0])
        all_rows = [sr] + [dr for dr, _ in targets_sorted]
        min_r = min(all_rows)
        max_r = max(all_rows)

        if len(targets_sorted) == 1 and targets_sorted[0][0] == sr:
            # Straight horizontal arrow
            dr, lbl = targets_sorted[0]
            for x in range(0, arrow_w - 1):
                grid[sr][x] = "─"
            grid[sr][arrow_w - 1] = "►"
            if lbl:
                tag = truncate_ansi(lbl, max(1, arrow_w - 3), "")
                start_x = max(1, (arrow_w - 1 - visible_len(tag)) // 2)
                label_overlays[sr] = (start_x, tag)
        else:
            # Orthogonal branching from sr -> trunk_x -> each dr
            for x in range(0, trunk_x):
                grid[sr][x] = "─"
            for r in range(min_r, max_r + 1):
                if r == min_r and r == sr and max_r > min_r:
                    grid[r][trunk_x] = "┬" if any(dr == sr for dr, _ in targets_sorted) else "─"
                elif r == max_r and max_r > min_r:
                    grid[r][trunk_x] = "╰"
                elif r == min_r and max_r > min_r:
                    grid[r][trunk_x] = "╭"
                elif r == sr or any(dr == r for dr, _ in targets_sorted):
                    grid[r][trunk_x] = "├"
                else:
                    grid[r][trunk_x] = "│"

            for dr, lbl in targets_sorted:
                for x in range(trunk_x + 1, arrow_w - 1):
                    grid[dr][x] = "─"
                grid[dr][arrow_w - 1] = "►"
                if lbl:
                    avail = max(1, arrow_w - trunk_x - 3)
                    tag = truncate_ansi(lbl, avail, "")
                    start_x = trunk_x + 1 + max(0, (avail - visible_len(tag)) // 2)
                    label_overlays[dr] = (start_x, tag)

    out_lines: list[str] = []
    for r in range(total_rows):
        row_chars = grid[r]
        if r in label_overlays:
            lx, tag = label_overlays[r]
            tlen = visible_len(tag)
            left = "".join(row_chars[:lx])
            right = "".join(row_chars[lx + tlen:])
            out_lines.append(f"{FG_BORDER}{left}{FG_ACCENT}{tag}{FG_BORDER}{right}{RESET}")
        else:
            line_str = "".join(row_chars)
            if line_str.strip():
                out_lines.append(f"{FG_BORDER}{line_str}{RESET}")
            else:
                out_lines.append(line_str)
    return out_lines


def render_flow_diagram(args: list[Any], width: int) -> list[str]:
    """Render a layered left-to-right box-drawing flow diagram with orthogonal branching."""
    edges, labels = _parse_flow_args(args)
    if not edges and not labels:
        return [f"{FG_MUTED}(empty flow diagram){RESET}"]

    # Compute topological layers (BFS longest-path layering)
    incoming: dict[str, int] = {k: 0 for k in labels}
    adj: dict[str, list[tuple[str, str]]] = {k: [] for k in labels}
    for s, d, lbl in edges:
        adj.setdefault(s, []).append((d, lbl))
        incoming[d] = incoming.get(d, 0) + 1
        incoming.setdefault(s, 0)

    roots = [k for k, deg in incoming.items() if deg == 0] or list(labels.keys())[:1]
    layer_of: dict[str, int] = {}
    queue = [(r, 0) for r in roots]
    while queue:
        cur, lyr = queue.pop(0)
        if cur in layer_of and layer_of[cur] >= lyr:
            continue
        layer_of[cur] = lyr
        for nxt, _ in adj.get(cur, []):
            if lyr < 8:
                queue.append((nxt, lyr + 1))

    for k in labels:
        layer_of.setdefault(k, 0)

    max_layer = max(layer_of.values()) if layer_of else 0
    layers: list[list[str]] = [[] for _ in range(max_layer + 1)]
    for k in labels:
        layers[layer_of[k]].append(k)

    n_cols = len(layers)
    # Compute auto-fitted box widths per column + arrow width
    max_lbl_in_col = [
        max((visible_len(labels.get(nid, nid)) for nid in col), default=6)
        for col in layers
    ]
    max_edge_lbl = max((visible_len(lbl) for _, _, lbl in edges), default=0)
    arrow_w = max(8, min(16, max_edge_lbl + 6)) if n_cols > 1 else 0

    avail_for_boxes = width - max(0, n_cols - 1) * arrow_w
    desired_widths = [max(10, min(26, ml + 4)) for ml in max_lbl_in_col]
    total_desired = sum(desired_widths)
    if total_desired > avail_for_boxes and avail_for_boxes > 0:
        scale = avail_for_boxes / max(1, total_desired)
        box_widths = [max(8, int(w * scale)) for w in desired_widths]
    else:
        box_widths = desired_widths

    if n_cols > 4 or any(bw < 10 for bw in box_widths) or (sum(box_widths) + max(0, n_cols - 1) * arrow_w > width):
        # Compact vertical tree fallback for narrow terminals
        bs = get_border_set()
        lines: list[str] = []
        for s, d, lbl in edges:
            tag = f" {FG_BORDER}{bs.h * 2}{FG_ACCENT}{lbl}{FG_BORDER}{bs.h * 2}►{RESET} " if lbl else f" {FG_BORDER}{bs.h * 2}►{RESET} "
            lines.append(
                truncate_ansi(
                    f"{FG_CARD_BORDER}[{RESET}{BOLD}{FG_HEADER}{labels.get(s, s)}{RESET}{FG_CARD_BORDER}]{RESET}"
                    f"{tag}"
                    f"{FG_CARD_BORDER}[{RESET}{BOLD}{FG_HEADER}{labels.get(d, d)}{RESET}{FG_CARD_BORDER}]{RESET}",
                    width,
                )
            )
        return lines

    max_nodes_in_col = max(len(col) for col in layers)
    total_rows = max_nodes_in_col * 4 - 1
    grid_rows: list[list[str]] = [[] for _ in range(total_rows)]
    mid_row_of: dict[str, int] = {}

    for ci, col_nodes in enumerate(layers):
        bw = box_widths[ci]
        col_lines: list[str] = []
        for ni, nid in enumerate(col_nodes):
            if ni > 0:
                col_lines.append(" " * bw)
            mid_row_of[nid] = len(col_lines) + 1
            col_lines.extend(_node_box(labels.get(nid, nid), bw))
        while len(col_lines) < total_rows:
            col_lines.append(" " * bw)

        for r in range(total_rows):
            grid_rows[r].append(col_lines[r])

        if ci < n_cols - 1:
            col_edges = [
                (s, d, lbl)
                for s, d, lbl in edges
                if layer_of.get(s) == ci and layer_of.get(d) == ci + 1
            ]
            next_mids: dict[str, int] = {
                nid: ni * 4 + 1 for ni, nid in enumerate(layers[ci + 1])
            }
            arrow_lines = _render_connector_col(total_rows, arrow_w, col_edges, mid_row_of, next_mids)
            for r in range(total_rows):
                grid_rows[r].append(arrow_lines[r])

    return [truncate_ansi("".join(row_parts), width) for row_parts in grid_rows]
