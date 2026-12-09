"""Multi-turn OpenUI Lang refinement helpers using merge_statements/editMode."""

from __future__ import annotations

import json
import re
from typing import Any

from ..lang import evaluate_program, parse_program

_REFINEMENT_RE = re.compile(
    r"\b(only\s+top\s+\d+|top\s+\d+|limit\s+(?:to\s+)?\d+|make\s+it\s+(?:a\s+)?(?:bar|line|area|pie|horizontal\s*bar|table)|"
    r"switch\s+to\s+(?:bar|line|area|pie|table)|convert\s+to\s+(?:bar|line|area|pie|table)|"
    r"filter\b|sort\b|hide\b|remove\b|keep\s+only\b|just\s+the\b)\b",
    re.I,
)


def is_refinement_prompt(prompt: str, current_program: str, matched_skill: Any = None) -> bool:
    """Return True if prompt should edit the active view via editMode rather than start fresh."""
    buf = (current_program or "").strip()
    if not buf or "welcome to viframe by openui" in buf:
        return False
    if _REFINEMENT_RE.search(prompt):
        return True
    if matched_skill is None:
        return True
    return False


def _find_primary_array_var(current_program: str) -> tuple[str, list[Any]] | None:
    """Locate the first top-level list variable (e.g. items, shows, coins, repos, procs)."""
    parsed = parse_program(current_program)
    non_root = "\n".join(l for l in current_program.splitlines() if not l.lstrip().startswith("root ="))
    for name in parsed.order:
        if name == "root" or name.startswith("$"):
            continue
        probe_ev = evaluate_program(parse_program(f"root = Probe({name})\n{non_root}"))
        if probe_ev.root and probe_ev.root.ordered_args:
            val = probe_ev.root.ordered_args[0]
            if isinstance(val, list) and val and isinstance(val[0], dict):
                return name, val
    return None


def _pick_label_and_numeric_field(rows: list[dict[str, Any]]) -> tuple[str, str] | None:
    if not rows:
        return None
    sample = rows[0]
    label_key = next((k for k in ("title", "name", "symbol", "label") if k in sample), None)
    num_key = next(
        (
            k
            for k in ("score", "price", "stars", "cpu", "mcap_b", "forks", "change_24h", "rss_mb")
            if k in sample and isinstance(sample[k], (int, float))
        ),
        None,
    )
    if label_key and num_key:
        return label_key, num_key
    return None


def build_local_refinement_patch(current_program: str, prompt: str) -> str | None:
    """Build a minimal OpenUI Lang editMode patch for common multi-turn refinements."""
    low = prompt.strip().lower()

    # 1. "only top N" / "top N" / "limit N"
    m_top = re.search(r"\b(?:only\s+top|top|limit(?:\s+to)?)\s+(\d+)\b", low)
    if m_top:
        n = max(1, int(m_top.group(1)))
        found = _find_primary_array_var(current_program)
        if found is not None:
            var_name, arr = found
            sliced = arr[:n]
            return f"{var_name} = {json.dumps(sliced)}"

    # 2. "make it a <chart> chart" / "switch to <chart> chart"
    m_chart = re.search(
        r"\b(bar\s*chart|line\s*chart|area\s*chart|pie\s*chart|horizontal\s*bar\s*chart|table)\b",
        low,
    )
    if m_chart:
        kind = re.sub(r"\s+", "", m_chart.group(1))
        parsed = parse_program(current_program)
        stmt_names = set(parsed.statements.keys())
        hdr_ref = "hdr, " if "hdr" in stmt_names else ""

        if kind == "table" and "tbl" in stmt_names:
            return f"root = Card([{hdr_ref}tbl])"

        found = _find_primary_array_var(current_program)
        if found is not None:
            var_name, arr = found
            fields = _pick_label_and_numeric_field(arr)
            if fields is not None:
                lbl_k, num_k = fields
                if kind == "barchart":
                    chart_stmt = f'chart = BarChart({var_name}.{lbl_k}, [Series({json.dumps(num_k.title())}, {var_name}.{num_k})])'
                elif kind == "linechart":
                    chart_stmt = f'chart = LineChart({var_name}.{lbl_k}, [Series({json.dumps(num_k.title())}, {var_name}.{num_k})])'
                elif kind == "areachart":
                    chart_stmt = f'chart = AreaChart({var_name}.{lbl_k}, [Series({json.dumps(num_k.title())}, {var_name}.{num_k})])'
                elif kind == "horizontalbarchart":
                    chart_stmt = f'chart = HorizontalBarChart({var_name}.{lbl_k}, [Series({json.dumps(num_k.title())}, {var_name}.{num_k})])'
                elif kind == "piechart":
                    chart_stmt = f"chart = PieChart({var_name}.{lbl_k}, {var_name}.{num_k})"
                else:
                    return None
                return f"root = Card([{hdr_ref}chart])\n{chart_stmt}"

    return None
