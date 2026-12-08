"""OpenUI Lang 1.0 source preparation, lexer, auto-closer, and statement splitter."""

from __future__ import annotations

import re
from dataclasses import dataclass

_STMT_START_RE = re.compile(r"^\s*\$?[a-zA-Z_][a-zA-Z0-9_]*\s*=(?!=)")

_VALUE_PREV_TOKENS = frozenset(
    {"Number", "String", "Bool", "Null", "Ident", "Type", "StateVar", "RParen", "RBrack"}
)


@dataclass(slots=True)
class Token:
    kind: str
    value: object
    line: int = 1


@dataclass(slots=True)
class RawStatement:
    name: str
    id_type: str  # "Ident" | "Type" | "StateVar"
    tokens: list[Token]
    line: int = 1


def strip_protocol_markers(text: str) -> str:
    """Strip `]]>openui:...` message protocol markers, keeping last content section."""
    if not text or "]]>openui:" not in text:
        return text or ""

    sections: list[tuple[str, list[str]]] = []
    current: tuple[str, list[str]] | None = None
    before_first: list[str] = []

    for raw_line in text.splitlines():
        line = raw_line.rstrip("\r")
        if line.startswith("]]>openui:"):
            rest = line[10:]
            m = re.match(r"^([a-zA-Z]+)", rest)
            kind = m.group(1) if m else "unknown"
            if kind == "content":
                current = ("content", [])
                sections.append(current)
            elif kind == "end":
                current = None
            else:
                current = (kind, [])
        else:
            if current is not None:
                current[1].append(line)
            elif not sections:
                before_first.append(line)

    if sections:
        return "\n".join(sections[-1][1])
    return "\n".join(before_first)


def _advance_dq_state(line: str, in_dq: bool) -> bool:
    """Track double-quoted string state across a line."""
    i = 0
    n = len(line)
    esc = False
    while i < n:
        c = line[i]
        if esc:
            esc = False
        elif in_dq:
            if c == "\\":
                esc = True
            elif c == '"':
                in_dq = False
        else:
            if c == '"':
                in_dq = True
        i += 1
    return in_dq


def _first_code_line_is_stmt(lines: list[str]) -> bool:
    for raw in lines:
        s = raw.strip()
        if not s or s.startswith("//") or s.startswith("#"):
            continue
        return bool(_STMT_START_RE.match(s))
    return False


def extract_fences(text: str) -> str:
    """Extract OpenUI Lang code from markdown code fences per Sec 1.2."""
    if "```" not in text:
        return text

    has_fence = False
    in_fence = False
    skip_fence = False
    in_dq = False
    fenced_blocks: list[list[str]] = []
    current_block: list[str] = []
    outside_lines: list[str] = []

    for raw_line in text.splitlines():
        line = raw_line.rstrip("\r")
        trimmed = line.strip()

        is_fence_line = False
        if not in_dq and trimmed.startswith("```"):
            rest = trimmed[3:]
            # Inline triple backticks on the same line are not a block fence
            if in_fence or "```" not in rest:
                is_fence_line = True

        if is_fence_line:
            has_fence = True
            rest = trimmed[3:]
            if not in_fence:
                in_fence = True
                in_dq = False
                m = re.match(r"^(\S+)(.*)$", rest)
                tag = m.group(1) if m else ""
                after_tag = m.group(2).strip() if m else ""
                skip_fence = tag == "openui-js"
                current_block = []
                if not skip_fence:
                    if tag and _STMT_START_RE.match(rest):
                        current_block.append(rest)
                        in_dq = _advance_dq_state(rest, False)
                    elif after_tag and _STMT_START_RE.match(after_tag):
                        current_block.append(after_tag)
                        in_dq = _advance_dq_state(after_tag, False)
            else:
                in_fence = False
                in_dq = False
                if not skip_fence and current_block:
                    fenced_blocks.append(current_block)
                skip_fence = False
                current_block = []
        else:
            if in_fence:
                if not skip_fence:
                    current_block.append(line)
                    in_dq = _advance_dq_state(line, in_dq)
            else:
                outside_lines.append(line)
                if in_dq or _STMT_START_RE.match(line):
                    in_dq = _advance_dq_state(line, in_dq)

    if in_fence and not skip_fence and current_block:
        fenced_blocks.append(current_block)

    if not has_fence:
        return text

    valid_blocks = [b for b in fenced_blocks if _first_code_line_is_stmt(b)]
    if valid_blocks:
        return "\n".join("\n".join(b) for b in valid_blocks)

    if fenced_blocks and not any(_STMT_START_RE.match(l.strip()) for l in outside_lines):
        return "\n".join("\n".join(b) for b in fenced_blocks)

    if any(_STMT_START_RE.match(l.strip()) for l in outside_lines):
        return "\n".join(outside_lines)

    return text


def strip_comments(text: str) -> str:
    """Strip `//` and `#` comments outside string literals."""
    out: list[str] = []
    i = 0
    n = len(text)
    in_str: str | None = None
    esc = False

    while i < n:
        c = text[i]
        if esc:
            out.append(c)
            esc = False
            i += 1
        elif in_str is not None:
            out.append(c)
            if c == "\\":
                esc = True
            elif c == in_str:
                in_str = None
            i += 1
        else:
            if c in ('"', "'"):
                in_str = c
                out.append(c)
                i += 1
            elif c == "#" or (c == "/" and i + 1 < n and text[i + 1] == "/"):
                while i < n and text[i] != "\n":
                    i += 1
            else:
                out.append(c)
                i += 1
    return "".join(out)


def auto_close(text: str) -> tuple[str, bool]:
    """Implicitly close unclosed strings and brackets per Sec 4 Rule 2."""
    stack: list[str] = []
    in_str: str | None = None
    esc = False

    for c in text:
        if esc:
            esc = False
        elif in_str is not None:
            if c == "\\":
                esc = True
            elif c == in_str:
                in_str = None
        else:
            if c in ('"', "'"):
                in_str = c
            elif c in ("(", "[", "{"):
                stack.append(c)
            elif c == ")" and stack and stack[-1] == "(":
                stack.pop()
            elif c == "]" and stack and stack[-1] == "[":
                stack.pop()
            elif c == "}" and stack and stack[-1] == "{":
                stack.pop()

    incomplete = (in_str is not None) or bool(stack)
    if not incomplete:
        return text, False

    parts = [text]
    if in_str is not None:
        if esc:
            parts.append("\\")
        parts.append(in_str)

    closing = {"(": ")", "[": "]", "{": "}"}
    for opener in reversed(stack):
        parts.append(closing[opener])
    return "".join(parts), True


def _decode_string(text: str, start_idx: int, quote: str, line_no: int) -> tuple[str, int, int]:
    i = start_idx + 1
    n = len(text)
    buf: list[str] = []
    cur_line = line_no
    while i < n:
        c = text[i]
        if c == quote:
            return "".join(buf), i + 1, cur_line
        if c == "\n":
            cur_line += 1
            buf.append(c)
            i += 1
        elif c == "\\":
            nxt = text[i + 1] if i + 1 < n else ""
            if nxt == "n":
                buf.append("\n")
                i += 2
            elif nxt == "t":
                buf.append("\t")
                i += 2
            elif nxt == "\\" or nxt == quote:
                buf.append(nxt)
                i += 2
            elif quote == '"' and nxt == "r":
                buf.append("\r")
                i += 2
            elif quote == '"' and nxt == "/":
                buf.append("/")
                i += 2
            elif quote == '"' and nxt == "u":
                hex_part = text[i + 2 : i + 6]
                if len(hex_part) == 4 and all(h in "0123456789abcdefABCDEF" for h in hex_part):
                    buf.append(chr(int(hex_part, 16)))
                    i += 6
                else:
                    buf.append("\\u")
                    i += 2
            elif nxt:
                if quote == "'":
                    buf.append("\\")
                    buf.append(nxt)
                else:
                    buf.append(nxt)
                i += 2
            else:
                i += 1
        else:
            buf.append(c)
            i += 1
    return "".join(buf), n, cur_line


def tokenize(text: str) -> list[Token]:
    """Tokenize prepared OpenUI Lang source text per Sec 1.3."""
    tokens: list[Token] = []
    i = 0
    n = len(text)
    line = 1

    while i < n:
        c = text[i]
        if c in (" ", "\t", "\r"):
            i += 1
        elif c == "\n":
            tokens.append(Token("Newline", "\n", line))
            line += 1
            i += 1
        elif c in ('"', "'"):
            val, next_i, next_line = _decode_string(text, i, c, line)
            tokens.append(Token("String", val, line))
            i = next_i
            line = next_line
        elif c == "$":
            j = i + 1
            if j < n and (text[j].isalpha() or text[j] == "_"):
                while j < n and (text[j].isalnum() or text[j] == "_"):
                    j += 1
                tokens.append(Token("StateVar", text[i:j], line))
                i = j
            else:
                i += 1
        elif c == "@":
            j = i + 1
            if j < n and (text[j].isalpha() or text[j] == "_"):
                while j < n and (text[j].isalnum() or text[j] == "_"):
                    j += 1
                tokens.append(Token("FuncName", text[i + 1 : j], line))
                i = j
            else:
                i += 1
        elif c.isdigit() or (
            c == "-"
            and i + 1 < n
            and text[i + 1].isdigit()
            and (not tokens or tokens[-1].kind not in _VALUE_PREV_TOKENS)
        ):
            j = i + (1 if c == "-" else 0)
            while j < n and text[j].isdigit():
                j += 1
            if j + 1 < n and text[j] == "." and text[j + 1].isdigit():
                j += 1
                while j < n and text[j].isdigit():
                    j += 1
            dangling_exp = False
            if j < n and text[j] in ("e", "E"):
                exp_j = j + 1
                if exp_j < n and text[exp_j] in ("+", "-"):
                    exp_j += 1
                if exp_j < n and text[exp_j].isdigit():
                    j = exp_j
                    while j < n and text[j].isdigit():
                        j += 1
                else:
                    j = exp_j
                    dangling_exp = True
            if dangling_exp:
                tokens.append(Token("Number", 0, line))
            else:
                raw_num = text[i:j]
                if "." in raw_num or "e" in raw_num or "E" in raw_num:
                    fval = float(raw_num)
                    tokens.append(Token("Number", int(fval) if fval.is_integer() else fval, line))
                else:
                    tokens.append(Token("Number", int(raw_num), line))
            i = j
        elif c.isalpha() or c == "_":
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] == "_"):
                j += 1
            word = text[i:j]
            if word == "true":
                tokens.append(Token("Bool", True, line))
            elif word == "false":
                tokens.append(Token("Bool", False, line))
            elif word == "null":
                tokens.append(Token("Null", None, line))
            elif word[0].isupper():
                tokens.append(Token("Type", word, line))
            else:
                tokens.append(Token("Ident", word, line))
            i = j
        else:
            two = text[i : i + 2]
            if two == "==":
                tokens.append(Token("Eq", "==", line))
                i += 2
            elif two == "!=":
                tokens.append(Token("Neq", "!=", line))
                i += 2
            elif two == ">=":
                tokens.append(Token("Gte", ">=", line))
                i += 2
            elif two == "<=":
                tokens.append(Token("Lte", "<=", line))
                i += 2
            elif two == "&&":
                tokens.append(Token("And", "&&", line))
                i += 2
            elif two == "||":
                tokens.append(Token("Or", "||", line))
                i += 2
            elif c == "=":
                tokens.append(Token("Equals", "=", line))
                i += 1
            elif c == "&":
                tokens.append(Token("And", "&&", line))
                i += 1
            elif c == "|":
                tokens.append(Token("Or", "||", line))
                i += 1
            elif c == ">":
                tokens.append(Token("Gt", ">", line))
                i += 1
            elif c == "<":
                tokens.append(Token("Lt", "<", line))
                i += 1
            elif c == "+":
                tokens.append(Token("Plus", "+", line))
                i += 1
            elif c == "-":
                tokens.append(Token("Minus", "-", line))
                i += 1
            elif c == "*":
                tokens.append(Token("Star", "*", line))
                i += 1
            elif c == "/":
                tokens.append(Token("Slash", "/", line))
                i += 1
            elif c == "%":
                tokens.append(Token("Percent", "%", line))
                i += 1
            elif c == "!":
                tokens.append(Token("Bang", "!", line))
                i += 1
            elif c == "?":
                tokens.append(Token("Question", "?", line))
                i += 1
            elif c == ":":
                tokens.append(Token("Colon", ":", line))
                i += 1
            elif c == ".":
                tokens.append(Token("Dot", ".", line))
                i += 1
            elif c == ",":
                tokens.append(Token("Comma", ",", line))
                i += 1
            elif c == "(":
                tokens.append(Token("LParen", "(", line))
                i += 1
            elif c == ")":
                tokens.append(Token("RParen", ")", line))
                i += 1
            elif c == "[":
                tokens.append(Token("LBrack", "[", line))
                i += 1
            elif c == "]":
                tokens.append(Token("RBrack", "]", line))
                i += 1
            elif c == "{":
                tokens.append(Token("LBrace", "{", line))
                i += 1
            elif c == "}":
                tokens.append(Token("RBrace", "}", line))
                i += 1
            else:
                # Unknown characters are skipped per Sec 1.3
                i += 1

    tokens.append(Token("EOF", "", line))
    return tokens


_OPERAND_TOKENS = frozenset({"Number", "String", "Bool", "Null", "Ident", "Type", "StateVar"})


def split_statements(tokens: list[Token]) -> list[RawStatement]:
    """Split tokens into `id = expr` statements following Sec 1.4 boundary rules."""
    stmts: list[RawStatement] = []
    pos = 0
    n = len(tokens)

    while pos < n:
        while pos < n and tokens[pos].kind == "Newline":
            pos += 1
        if pos >= n or tokens[pos].kind == "EOF":
            break

        tok = tokens[pos]
        if tok.kind not in ("Ident", "Type", "StateVar"):
            while pos < n and tokens[pos].kind not in ("Newline", "EOF"):
                pos += 1
            continue

        name = str(tok.value)
        id_type = tok.kind
        start_line = tok.line
        pos += 1

        if pos >= n or tokens[pos].kind != "Equals":
            while pos < n and tokens[pos].kind not in ("Newline", "EOF"):
                pos += 1
            continue

        pos += 1  # consume '='
        expr: list[Token] = []
        depth = 0
        # Track open ternaries at depth 0: list of dicts {phase: "true"|"false", has_operand: bool}
        ternaries: list[dict[str, object]] = []

        while pos < n and tokens[pos].kind != "EOF":
            tt = tokens[pos].kind
            if tt == "Newline":
                ternary_open = any(
                    (t["phase"] == "true") or (t["phase"] == "false" and not t["has_operand"])
                    for t in ternaries
                )
                if depth > 0 or ternary_open:
                    pos += 1
                    continue

                peek = pos + 1
                while peek < n and tokens[peek].kind == "Newline":
                    peek += 1
                next_k = tokens[peek].kind if peek < n else "EOF"
                if next_k == "Question":
                    pos += 1
                    continue
                if next_k == "Colon" and any(t["phase"] == "true" for t in ternaries):
                    pos += 1
                    continue
                break

            if tt in ("LParen", "LBrack", "LBrace"):
                depth += 1
                if depth == 1 and ternaries and ternaries[-1]["phase"] == "false":
                    ternaries[-1]["has_operand"] = True
            elif tt in ("RParen", "RBrack", "RBrace") and depth > 0:
                depth -= 1
                if depth == 0:
                    while ternaries and ternaries[-1]["phase"] == "false" and ternaries[-1]["has_operand"]:
                        ternaries.pop()
            elif depth == 0:
                if tt == "Question":
                    ternaries.append({"phase": "true", "has_operand": False})
                elif tt == "Colon":
                    for idx in range(len(ternaries) - 1, -1, -1):
                        if ternaries[idx]["phase"] == "true":
                            ternaries[idx]["phase"] = "false"
                            ternaries[idx]["has_operand"] = False
                            break
                elif tt in _OPERAND_TOKENS:
                    if ternaries:
                        top = ternaries[-1]
                        top["has_operand"] = True
                        if top["phase"] == "false":
                            # Peek ahead: if no binary/postfix op continues this operand, keep open until next op/newline
                            pass
                elif tt in ("Bang", "Minus") and ternaries and not ternaries[-1]["has_operand"]:
                    pass

            expr.append(tokens[pos])
            pos += 1

        if expr:
            stmts.append(RawStatement(name=name, id_type=id_type, tokens=expr, line=start_line))

    return stmts
