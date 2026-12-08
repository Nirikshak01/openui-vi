"""Markdown, Unicode math formatter, and syntax-highlighted CodeBlock renderer."""

from __future__ import annotations

import re

from .ansi import (
    BOLD,
    FG_ACCENT,
    FG_CYAN,
    FG_GREEN,
    FG_HEADER,
    FG_MUTED,
    FG_ORANGE,
    FG_SUBTITLE,
    FG_TEXT,
    FG_YELLOW,
    ITALIC,
    RESET,
    truncate_ansi,
    wrap_plain,
)

_SUPERSCRIPTS = str.maketrans("0123456789+-=()", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾")
_SUBSCRIPTS = str.maketrans("0123456789+-=()", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎")


def format_unicode_math(text: str) -> str:
    """Enhance inline math expressions with clean Unicode glyphs (x^3 -> x³, sqrt -> √, etc.)."""
    s = str(text or "")
    s = s.replace("<=", "≤").replace(">=", "≥").replace("!=", "≠").replace("+-", "±").replace("->", "→")
    s = re.sub(r"\bsqrt\(", "√(", s)
    s = re.sub(r"\bpi\b", "π", s)
    s = re.sub(r"\binfinity\b|\binf\b", "∞", s)
    s = re.sub(r"\^([0-9+\-=()]+)", lambda m: m.group(1).translate(_SUPERSCRIPTS), s)
    s = re.sub(r"_([0-9]+)", lambda m: m.group(1).translate(_SUBSCRIPTS), s)
    return s


def _style_inline_md(line: str) -> str:
    s = format_unicode_math(line)
    s = re.sub(r"\*\*(.+?)\*\*", lambda m: f"{BOLD}{FG_TEXT}{m.group(1)}{RESET}", s)
    s = re.sub(r"`([^`]+)`", lambda m: f"{FG_YELLOW}{m.group(1)}{RESET}", s)
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", lambda m: f"{FG_CYAN}{m.group(1)}{RESET} {FG_MUTED}({m.group(2)}){RESET}", s)
    return s


def render_markdown(md: str, width: int) -> list[str]:
    lines: list[str] = []
    in_code = False
    for raw in str(md or "").splitlines():
        line = raw.rstrip("\r")
        if line.strip().startswith("```"):
            in_code = not in_code
            if in_code:
                lang = line.strip()[3:].strip() or "code"
                lines.append(f"{FG_YELLOW}┌─ {lang} ─{RESET}")
            else:
                lines.append(f"{FG_YELLOW}└────────{RESET}")
        elif in_code:
            lines.append(f"{FG_ORANGE}  {truncate_ansi(line, max(4, width - 2))}{RESET}")
        else:
            m_head = re.match(r"^(#+)\s+(.*)$", line)
            if m_head:
                for w in wrap_plain(format_unicode_math(m_head.group(2)), width):
                    lines.append(f"{BOLD}{FG_HEADER}{w}{RESET}")
            elif re.match(r"^\s*[-*]\s+", line):
                body = re.sub(r"^\s*[-*]\s+", "", line)
                wrapped = wrap_plain(body, max(6, width - 2))
                for idx, w in enumerate(wrapped):
                    prefix = f"{FG_ACCENT}• {RESET}" if idx == 0 else "  "
                    lines.append(prefix + _style_inline_md(w))
            elif line.strip().startswith("> "):
                body = line.strip()[2:]
                for w in wrap_plain(body, max(6, width - 2)):
                    lines.append(f"{FG_ACCENT}┃ {ITALIC}{FG_SUBTITLE}{_style_inline_md(w)}{RESET}")
            else:
                for w in wrap_plain(line, width):
                    lines.append(_style_inline_md(w))
    return lines or [""]


_CODE_TOKEN_RE = re.compile(
    r'(?P<str>"[^"\\]*(?:\\.[^"\\]*)*"|\'[^\'\\]*(?:\\.[^\'\\]*)*\')'
    r"|(?P<kw>\b(?:def|class|return|if|elif|else|for|while|import|from|as|async|await|try|except|const|let|var|function|local|end|then|true|false|null|None|True|False)\b)"
    r"|(?P<num>\b\d+(?:\.\d+)?\b)"
)


def highlight_code_line(line: str, lang: str = "") -> str:
    stripped = line.lstrip()
    if stripped.startswith("#") or stripped.startswith("//") or stripped.startswith("--"):
        return f"{FG_MUTED}{line}{RESET}"

    def _repl(m: re.Match[str]) -> str:
        if m.group("str") is not None:
            return f"{FG_GREEN}{m.group(0)}{FG_TEXT}"
        if m.group("kw") is not None:
            return f"{FG_ACCENT}{m.group(0)}{FG_TEXT}"
        return f"{FG_ORANGE}{m.group(0)}{FG_TEXT}"

    return f"{FG_TEXT}{_CODE_TOKEN_RE.sub(_repl, line)}{RESET}"
