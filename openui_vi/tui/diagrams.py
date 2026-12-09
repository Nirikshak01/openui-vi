"""Box-drawing Flow / Tree / Graph Diagram renderer for OpenUI Lang."""

from __future__ import annotations

from typing import Any

from .ansi import BOLD, FG_ACCENT, FG_BORDER, FG_CARD_BORDER, FG_HEADER, FG_MUTED, FG_TEXT, RESET, pad_ansi, truncate_ansi, visible_len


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
    iw = max(4, box_w - 4)
    txt = pad_ansi(truncate_ansi(label, iw), iw)
    return [
        f"{FG_CARD_BORDER}╭{'─' * (box_w - 2)}╮{RESET}",
        f"{FG_CARD_BORDER}│{RESET} {BOLD}{FG_HEADER}{txt}{RESET} {FG_CARD_BORDER}│{RESET}",
        f"{FG_CARD_BORDER}╰{'─' * (box_w - 2)}╯{RESET}",
    ]


def render_flow_diagram(args: list[Any], width: int) -> list[str]:
    """Render a layered left-to-right box-drawing flow diagram."""
    edges, labels = _parse_flow_args(args)
    if not edges and not labels:
        return [f"{FG_MUTED}(empty flow diagram){RESET}"]

    # Compute topological layers (BFS from roots)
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
    # Check if wide enough for horizontal layered layout
    arrow_w = 10
    box_w = max(12, min(20, (width - max(0, n_cols - 1) * arrow_w) // max(1, n_cols)))
    if box_w < 12 or n_cols > 4:
        # Compact vertical tree fallback for narrow terminals
        lines: list[str] = []
        for s, d, lbl in edges:
            tag = f" {FG_ACCENT}──{lbl}──►{RESET} " if lbl else f" {FG_BORDER}──►{RESET} "
            lines.append(truncate_ansi(f"{FG_CARD_BORDER}[{RESET}{BOLD}{FG_HEADER}{labels.get(s, s)}{RESET}{FG_CARD_BORDER}]{RESET}{tag}{FG_CARD_BORDER}[{RESET}{BOLD}{FG_HEADER}{labels.get(d, d)}{RESET}{FG_CARD_BORDER}]{RESET}", width))
        return lines

    # Render each layer column vertically and stitch horizontally with labeled arrows
    max_nodes_in_col = max(len(col) for col in layers)
    total_rows = max_nodes_in_col * 4 - 1
    grid_rows: list[list[str]] = [[] for _ in range(total_rows)]

    for ci, col_nodes in enumerate(layers):
        col_lines: list[str] = []
        for ni, nid in enumerate(col_nodes):
            if ni > 0:
                col_lines.append(" " * box_w)
            col_lines.extend(_node_box(labels.get(nid, nid), box_w))
        while len(col_lines) < total_rows:
            col_lines.append(" " * box_w)

        for r in range(total_rows):
            grid_rows[r].append(col_lines[r])

        if ci < n_cols - 1:
            # Find edge labels between layer ci and ci+1
            col_edges = [(s, d, lbl) for s, d, lbl in edges if layer_of.get(s) == ci and layer_of.get(d) == ci + 1]
            arrow_lines = [" " * arrow_w for _ in range(total_rows)]
            for e_idx, (_s, _d, lbl) in enumerate(col_edges[:max_nodes_in_col]):
                mid_r = min(total_rows - 1, e_idx * 4 + 1)
                tag = truncate_ansi(lbl, arrow_w - 3, "")
                dashes = max(1, arrow_w - 2 - len(tag))
                left_d = dashes // 2
                right_d = dashes - left_d
                arrow_lines[mid_r] = (
                    f"{FG_BORDER}{'─' * left_d}{FG_ACCENT}{tag}{FG_BORDER}{'─' * right_d}►{RESET}"
                )
            for r in range(total_rows):
                grid_rows[r].append(arrow_lines[r])

    return [truncate_ansi("".join(row_parts), width) for row_parts in grid_rows]
