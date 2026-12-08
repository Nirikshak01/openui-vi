"""OpenUI Lang 1.0 Section 7 incremental statement merging (editMode)."""

from __future__ import annotations

from dataclasses import dataclass

from .lexer import (
    RawStatement,
    Token,
    extract_fences,
    split_statements,
    strip_comments,
    strip_protocol_markers,
    tokenize,
)
from .parser import _collect_refs, parse_expression_tokens


@dataclass
class _StatementBlock:
    name: str
    is_state: bool
    is_null_delete: bool
    text: str
    refs: set[str]


def _extract_raw_statement_texts(source: str) -> list[_StatementBlock]:
    """Extract statements using exact Sec 1.2 + 1.4 boundary rules."""
    stripped = strip_protocol_markers(source or "")
    extracted = extract_fences(stripped)
    no_comments = strip_comments(extracted)
    tokens = tokenize(no_comments)
    raw_stmts: list[RawStatement] = split_statements(tokens)

    # Reconstruct exact statement boundaries by line spans from tokens
    lines = no_comments.splitlines()
    blocks: list[_StatementBlock] = []

    for idx, st in enumerate(raw_stmts):
        start_line = st.line  # 1-indexed
        if idx + 1 < len(raw_stmts):
            end_line = raw_stmts[idx + 1].line - 1
        else:
            end_line = len(lines)

        # Trim trailing blank lines from this statement block
        while end_line > start_line and (end_line - 1 < len(lines)) and not lines[end_line - 1].strip():
            end_line -= 1

        stmt_text = "\n".join(lines[start_line - 1 : end_line]).strip()
        ast = parse_expression_tokens(st.tokens)
        is_null_del = ast.kind == "literal" and ast.is_null
        blocks.append(
            _StatementBlock(
                name=st.name,
                is_state=(st.id_type == "StateVar"),
                is_null_delete=is_null_del,
                text=stmt_text,
                refs=_collect_refs(ast),
            )
        )

    return blocks


def merge_statements(current_program: str, patch_text: str) -> str:
    """Merge an edit-mode patch into `current_program` per Spec Section 7.

    - Existing statement names are replaced in-place (or kept in order, last wins).
    - New statement names are appended.
    - Top-level `name = null` deletes the statement (including `$state` declarations).
    - Unreachable statements from `root` are garbage-collected (when `root` exists),
      preserving state declarations and query/mutation dependencies.
    """
    base_blocks = _extract_raw_statement_texts(current_program)
    patch_blocks = _extract_raw_statement_texts(patch_text)

    ordered_names: list[str] = []
    by_name: dict[str, _StatementBlock] = {}

    for b in base_blocks:
        if b.name not in by_name:
            ordered_names.append(b.name)
        by_name[b.name] = b

    for pb in patch_blocks:
        if pb.is_null_delete:
            by_name.pop(pb.name, None)
            if pb.name in ordered_names:
                ordered_names.remove(pb.name)
        else:
            if pb.name not in by_name:
                ordered_names.append(pb.name)
            by_name[pb.name] = pb

    # GC unreachable value statements if `root` exists (Sec 7)
    if "root" in by_name:
        reachable: set[str] = set()

        def walk(name: str) -> None:
            if name in reachable or name not in by_name:
                return
            reachable.add(name)
            for ref in by_name[name].refs:
                walk(ref)

        walk("root")
        for n in ordered_names:
            blk = by_name[n]
            if blk.text.startswith(f"{n} = Query(") or blk.text.startswith(f"{n} = Mutation("):
                walk(n)

        kept_names = [
            n
            for n in ordered_names
            if by_name[n].is_state or n in reachable
        ]
    else:
        kept_names = ordered_names

    return "\n".join(by_name[n].text for n in kept_names if n in by_name)
