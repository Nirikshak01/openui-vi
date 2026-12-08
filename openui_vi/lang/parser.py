"""OpenUI Lang 1.0 schema loader, AST parser, streaming parser, and static validator."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .lexer import (
    RawStatement,
    Token,
    auto_close,
    extract_fences,
    split_statements,
    strip_comments,
    strip_protocol_markers,
    tokenize,
)

BUILTIN_FUNCTIONS = frozenset(
    {"Count", "First", "Last", "Sum", "Avg", "Min", "Max", "Filter", "Sort", "Round", "Abs", "Floor", "Ceil", "Each"}
)
BUILTIN_ACTIONS = frozenset({"Set", "Reset", "Run", "ToAssistant", "OpenUrl"})
DEFAULT_CUSTOM_ACTIONS = frozenset({"DrillDown", "CopyToClipboard"})
RESERVED_CALLS = frozenset({"Query", "Mutation", "Action"})

_BINDING_SIG_RE = re.compile(r"(\w+)\??:\s*\$binding<")


@dataclass
class PropSpec:
    name: str
    schema: dict[str, Any]
    required: bool = False
    has_default: bool = False
    default: Any = None
    bindable: bool = False


@dataclass
class ComponentSpec:
    name: str
    props: list[PropSpec]
    description: str = ""
    signature: str = ""


@dataclass
class FunctionSpec:
    name: str
    params: list[PropSpec]
    returns: dict[str, Any] = field(default_factory=dict)
    description: str = ""


@dataclass
class ActionSpec:
    name: str
    params: list[PropSpec]
    description: str = ""


class LibrarySchema:
    """Parsed LibrarySpec / JSON Schema for validation and prompt metadata."""

    def __init__(self, spec: dict[str, Any]):
        self.raw = spec
        self.root: str | None = spec.get("root")
        schema = spec.get("schema", spec)
        defs = schema.get("$defs", {})
        top_props = schema.get("properties", {})
        comp_meta = spec.get("components", {})

        self.components: dict[str, ComponentSpec] = {}
        for comp_name in top_props.keys():
            cdef = defs.get(comp_name, {})
            req_set = set(cdef.get("required", []))
            sig = comp_meta.get(comp_name, {}).get("signature", "")
            bindable_set = set(_BINDING_SIG_RE.findall(sig))
            props: list[PropSpec] = []
            for pname, pschema in cdef.get("properties", {}).items():
                has_def = "default" in pschema
                props.append(
                    PropSpec(
                        name=pname,
                        schema=pschema,
                        required=pname in req_set,
                        has_default=has_def,
                        default=pschema.get("default"),
                        bindable=pname in bindable_set,
                    )
                )
            self.components[comp_name] = ComponentSpec(
                name=comp_name,
                props=props,
                description=cdef.get("description") or comp_meta.get(comp_name, {}).get("description", ""),
                signature=sig,
            )

        self.functions: dict[str, FunctionSpec] = {}
        for fname, fdef in schema.get("functions", {}).items():
            fparams = fdef.get("params", {})
            req_set = set(fparams.get("required", []))
            plist = [
                PropSpec(
                    name=pname,
                    schema=pschema,
                    required=pname in req_set,
                    has_default="default" in pschema,
                    default=pschema.get("default"),
                )
                for pname, pschema in fparams.get("properties", {}).items()
            ]
            self.functions[fname] = FunctionSpec(
                name=fname,
                params=plist,
                returns=fdef.get("returns", {}),
                description=fdef.get("description", ""),
            )

        self.actions: dict[str, ActionSpec] = {}
        for aname, adef in schema.get("actions", {}).items():
            aparams = adef.get("params", {})
            req_set = set(aparams.get("required", []))
            plist = [
                PropSpec(
                    name=pname,
                    schema=pschema,
                    required=pname in req_set,
                    has_default="default" in pschema,
                    default=pschema.get("default"),
                )
                for pname, pschema in aparams.get("properties", {}).items()
            ]
            self.actions[aname] = ActionSpec(
                name=aname,
                params=plist,
                description=adef.get("description", ""),
            )

        self.defs = defs


@dataclass
class OpenUIError:
    code: str
    statementId: str | None = None
    component: str | None = None
    path: str | None = None
    message: str = ""
    hint: str | None = None
    source: str = "parser"
    severity: str | None = None

    def to_summary(self) -> dict[str, Any]:
        out: dict[str, Any] = {"code": self.code}
        if self.statementId is not None:
            out["statementId"] = self.statementId
        return out

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"source": self.source, "code": self.code, "message": self.message}
        if self.statementId is not None:
            d["statementId"] = self.statementId
        if self.component is not None:
            d["component"] = self.component
        if self.path is not None:
            d["path"] = self.path
        if self.hint is not None:
            d["hint"] = self.hint
        if self.severity is not None:
            d["severity"] = self.severity
        return d


# ── Expression AST ──


@dataclass
class ExprNode:
    kind: str
    value: Any = None
    is_null: bool = False
    name: str = ""
    is_func: bool = False
    args: list[ExprNode] = field(default_factory=list)
    items: list[ExprNode] = field(default_factory=list)
    entries: list[tuple[str, ExprNode]] = field(default_factory=list)
    obj: ExprNode | None = None
    field_name: str = ""
    index: ExprNode | None = None
    op: str = ""
    left: ExprNode | None = None
    right: ExprNode | None = None
    operand: ExprNode | None = None
    cond: ExprNode | None = None
    when_true: ExprNode | None = None
    when_false: ExprNode | None = None
    target: str = ""


def parse_expression_tokens(tokens: list[Token]) -> ExprNode:
    pos = 0
    n = len(tokens)

    def peek(offset: int = 0) -> Token | None:
        idx = pos + offset
        return tokens[idx] if idx < n else None

    def advance() -> Token | None:
        nonlocal pos
        if pos < n:
            t = tokens[pos]
            pos += 1
            return t
        return None

    def parse_primary() -> ExprNode:
        tok = peek()
        if tok is None:
            return ExprNode(kind="literal", value=None)

        if tok.kind in ("String", "Number", "Bool"):
            advance()
            return ExprNode(kind="literal", value=tok.value)
        if tok.kind == "Null":
            advance()
            return ExprNode(kind="literal", value=None, is_null=True)
        if tok.kind == "LParen":
            advance()
            inner = parse_assignment()
            if peek() and peek().kind == "RParen":
                advance()
            return inner
        if tok.kind == "LBrack":
            advance()
            items: list[ExprNode] = []
            while peek() and peek().kind != "RBrack":
                if peek().kind == "Comma":
                    advance()
                else:
                    items.append(parse_assignment())
                    if peek() and peek().kind == "Comma":
                        advance()
            if peek() and peek().kind == "RBrack":
                advance()
            return ExprNode(kind="array", items=items)
        if tok.kind == "LBrace":
            advance()
            entries: list[tuple[str, ExprNode]] = []
            while peek() and peek().kind != "RBrace":
                if peek().kind == "Comma":
                    advance()
                else:
                    ktok = advance()
                    key = "?"
                    if ktok is not None:
                        if ktok.kind == "StateVar":
                            key = str(ktok.value)[1:]
                        elif ktok.kind in ("Ident", "Type", "String", "Number", "Bool", "Null"):
                            if ktok.kind == "Bool":
                                key = "true" if ktok.value else "false"
                            elif ktok.kind == "Null":
                                key = "null"
                            else:
                                key = str(ktok.value)
                    if peek() and peek().kind == "Colon":
                        advance()
                    val = parse_assignment()
                    entries.append((key, val))
                    if peek() and peek().kind == "Comma":
                        advance()
            if peek() and peek().kind == "RBrace":
                advance()
            return ExprNode(kind="object", entries=entries)
        if tok.kind in ("Type", "FuncName"):
            nxt = peek(1)
            if nxt and nxt.kind == "LParen":
                is_func = tok.kind == "FuncName"
                name = str(tok.value)
                advance()
                advance()
                args: list[ExprNode] = []
                while peek() and peek().kind != "RParen":
                    if peek().kind == "Comma":
                        advance()
                    else:
                        args.append(parse_assignment())
                        if peek() and peek().kind == "Comma":
                            advance()
                if peek() and peek().kind == "RParen":
                    advance()
                return ExprNode(kind="call", name=name, is_func=is_func, args=args)
            advance()
            return ExprNode(kind="ref", name=str(tok.value))
        if tok.kind in ("Ident", "StateVar"):
            advance()
            return ExprNode(kind="ref", name=str(tok.value))

        advance()
        return ExprNode(kind="literal", value=None)

    def parse_postfix() -> ExprNode:
        expr = parse_primary()
        while peek():
            tok = peek()
            if tok.kind == "Dot":
                advance()
                ftok = peek()
                if ftok:
                    advance()
                    if ftok.kind == "StateVar":
                        fld = str(ftok.value)[1:]
                    elif ftok.kind == "Bool":
                        fld = "true" if ftok.value else "false"
                    elif ftok.kind == "Null":
                        fld = "null"
                    elif ftok.kind in ("Ident", "Type", "String", "Number"):
                        fld = str(ftok.value)
                    else:
                        fld = "?"
                    expr = ExprNode(kind="member", obj=expr, field_name=fld)
            elif tok.kind == "LBrack":
                advance()
                idx = parse_assignment()
                if peek() and peek().kind == "RBrack":
                    advance()
                expr = ExprNode(kind="index", obj=expr, index=idx)
            else:
                break
        return expr

    def parse_unary() -> ExprNode:
        tok = peek()
        if tok and tok.kind in ("Bang", "Minus"):
            advance()
            return ExprNode(kind="unary", op=str(tok.value), operand=parse_unary())
        return parse_postfix()

    def parse_multiplicative() -> ExprNode:
        left = parse_unary()
        while peek() and peek().kind in ("Star", "Slash", "Percent"):
            op = str(advance().value)
            left = ExprNode(kind="binary", op=op, left=left, right=parse_unary())
        return left

    def parse_additive() -> ExprNode:
        left = parse_multiplicative()
        while peek() and peek().kind in ("Plus", "Minus"):
            op = str(advance().value)
            left = ExprNode(kind="binary", op=op, left=left, right=parse_multiplicative())
        return left

    def parse_comparison() -> ExprNode:
        left = parse_additive()
        while peek() and peek().kind in ("Gt", "Lt", "Gte", "Lte"):
            op = str(advance().value)
            left = ExprNode(kind="binary", op=op, left=left, right=parse_additive())
        return left

    def parse_equality() -> ExprNode:
        left = parse_comparison()
        while peek() and peek().kind in ("Eq", "Neq"):
            op = str(advance().value)
            left = ExprNode(kind="binary", op=op, left=left, right=parse_comparison())
        return left

    def parse_and() -> ExprNode:
        left = parse_equality()
        while peek() and peek().kind == "And":
            advance()
            left = ExprNode(kind="binary", op="&&", left=left, right=parse_equality())
        return left

    def parse_or() -> ExprNode:
        left = parse_and()
        while peek() and peek().kind == "Or":
            advance()
            left = ExprNode(kind="binary", op="||", left=left, right=parse_and())
        return left

    def parse_ternary() -> ExprNode:
        cond = parse_or()
        if peek() and peek().kind == "Question":
            advance()
            wt = parse_ternary()
            if peek() and peek().kind == "Colon":
                advance()
            wf = parse_ternary()
            return ExprNode(kind="ternary", cond=cond, when_true=wt, when_false=wf)
        return cond

    def parse_assignment() -> ExprNode:
        tok = peek()
        nxt = peek(1)
        if tok and tok.kind == "StateVar" and nxt and nxt.kind == "Equals":
            advance()
            advance()
            rhs = parse_assignment()
            return ExprNode(kind="binding_assign", target=str(tok.value), operand=rhs)
        return parse_ternary()

    return parse_assignment()


@dataclass
class Statement:
    name: str
    kind: str  # "query" | "mutation" | "state" | "value"
    ast: ExprNode
    line: int = 1


@dataclass
class ParseResult:
    statements: dict[str, Statement]
    order: list[str]
    entry_id: str | None
    fallback_entry: bool
    state_declarations: dict[str, ExprNode]
    query_statements: list[Statement]
    mutation_statements: list[Statement]
    unresolved: list[str]
    orphans: list[str]
    errors: list[OpenUIError]
    incomplete: bool
    schema: LibrarySchema | None = None


def _collect_state_vars(node: ExprNode | None) -> set[str]:
    if node is None:
        return set()
    vars_found: set[str] = set()
    if node.kind == "ref" and node.name.startswith("$"):
        vars_found.add(node.name)
    elif node.kind == "binding_assign" and node.target.startswith("$"):
        vars_found.add(node.target)
    for item in node.items:
        vars_found |= _collect_state_vars(item)
    for _, v in node.entries:
        vars_found |= _collect_state_vars(v)
    for a in node.args:
        vars_found |= _collect_state_vars(a)
    for child in (node.obj, node.index, node.operand, node.left, node.right, node.cond, node.when_true, node.when_false):
        if child is not None:
            vars_found |= _collect_state_vars(child)
    return vars_found


def _collect_refs(node: ExprNode | None, bound_vars: set[str] | None = None) -> set[str]:
    if node is None:
        return set()
    bvars = bound_vars or set()
    refs: set[str] = set()
    if node.kind == "ref":
        if not node.name.startswith("$") and node.name not in bvars:
            refs.add(node.name)
        return refs
    if node.kind == "array":
        for item in node.items:
            refs |= _collect_refs(item, bvars)
    elif node.kind == "object":
        for _, v in node.entries:
            refs |= _collect_refs(v, bvars)
    elif node.kind == "call":
        if node.is_func and node.name == "Each" and len(node.args) >= 3:
            refs |= _collect_refs(node.args[0], bvars)
            loop_var = node.args[1].value if node.args[1].kind == "literal" and isinstance(node.args[1].value, str) else None
            inner_bound = set(bvars)
            if loop_var:
                inner_bound.add(loop_var)
            refs |= _collect_refs(node.args[2], inner_bound)
        elif node.is_func and node.name in ("Set", "Reset", "Run"):
            for i, a in enumerate(node.args):
                if i == 0 and node.name == "Set":
                    continue
                if node.name == "Reset":
                    continue
                if node.name == "Run" and a.kind == "ref":
                    refs.add(a.name)
                else:
                    refs |= _collect_refs(a, bvars)
        else:
            for a in node.args:
                refs |= _collect_refs(a, bvars)
    elif node.kind in ("member", "index"):
        refs |= _collect_refs(node.obj, bvars)
        refs |= _collect_refs(node.index, bvars)
    elif node.kind in ("unary", "binding_assign"):
        refs |= _collect_refs(node.operand, bvars)
    elif node.kind == "binary":
        refs |= _collect_refs(node.left, bvars)
        refs |= _collect_refs(node.right, bvars)
    elif node.kind == "ternary":
        refs |= _collect_refs(node.cond, bvars)
        refs |= _collect_refs(node.when_true, bvars)
        refs |= _collect_refs(node.when_false, bvars)
    return refs


def _classify_statement(raw: RawStatement, ast: ExprNode) -> Statement:
    if ast.kind == "call" and not ast.is_func and ast.name == "Query":
        return Statement(name=raw.name, kind="query", ast=ast, line=raw.line)
    if ast.kind == "call" and not ast.is_func and ast.name == "Mutation":
        return Statement(name=raw.name, kind="mutation", ast=ast, line=raw.line)
    if raw.id_type == "StateVar":
        return Statement(name=raw.name, kind="state", ast=ast, line=raw.line)
    return Statement(name=raw.name, kind="value", ast=ast, line=raw.line)


def _detect_query_cycles(queries: list[Statement], statements: dict[str, Statement]) -> set[str]:
    q_names = {q.name for q in queries}

    def query_deps(stmt_name: str, seen: set[str]) -> set[str]:
        if stmt_name in seen or stmt_name not in statements:
            return set()
        seen = seen | {stmt_name}
        deps: set[str] = set()
        for ref in _collect_refs(statements[stmt_name].ast):
            if ref in q_names:
                deps.add(ref)
            elif ref in statements:
                deps |= query_deps(ref, seen)
        return deps

    graph: dict[str, set[str]] = {}
    for q in queries:
        graph[q.name] = query_deps(q.name, set())

    in_cycle: set[str] = set()
    for start in q_names:
        visited: set[str] = set()
        stack = list(graph.get(start, ()))
        while stack:
            cur = stack.pop()
            if cur == start:
                in_cycle.add(start)
                break
            if cur not in visited:
                visited.add(cur)
                stack.extend(graph.get(cur, ()))
    return in_cycle


def _is_component_only_schema(pschema: dict[str, Any], schema: LibrarySchema) -> bool:
    if "$ref" in pschema:
        ref = pschema["$ref"].split("/")[-1]
        return ref in schema.components
    if "anyOf" in pschema:
        opts = pschema["anyOf"]
        return bool(opts) and all(
            "$ref" in o and o["$ref"].split("/")[-1] in schema.components for o in opts
        )
    return False


def _is_action_schema(pschema: dict[str, Any], schema: LibrarySchema) -> bool:
    if "$ref" in pschema:
        ref = pschema["$ref"].split("/")[-1]
        return ref == "ActionExpression" or ref in schema.actions or ref in ("OpenUrl", "ToAssistant")
    if "anyOf" in pschema:
        opts = pschema["anyOf"]
        return any(
            "$ref" in o and (o["$ref"].split("/")[-1] in ("ActionExpression", "OpenUrl", "ToAssistant") or o["$ref"].split("/")[-1] in schema.actions)
            for o in opts
        )
    return False


def _check_literal_against_schema(
    val: Any, pschema: dict[str, Any], schema: LibrarySchema, is_final: bool
) -> bool:
    """Return True if a known literal value matches JSON Schema."""
    if "anyOf" in pschema:
        return any(_check_literal_against_schema(val, sub, schema, is_final) for sub in pschema["anyOf"])

    if "enum" in pschema:
        if not is_final:
            # Sec 8.2: enum checks wait for stream end
            return isinstance(val, str) or val in pschema["enum"]
        return val in pschema["enum"]

    if "const" in pschema:
        return val == pschema["const"]

    ptype = pschema.get("type")
    if ptype == "string":
        return isinstance(val, str)
    if ptype == "number":
        return isinstance(val, (int, float)) and not isinstance(val, bool)
    if ptype == "integer":
        return isinstance(val, int) and not isinstance(val, bool)
    if ptype == "boolean":
        return isinstance(val, bool)
    if ptype == "array":
        return isinstance(val, list)
    if ptype == "object":
        return isinstance(val, dict)
    return True


def _validate_ast_statics(
    node: ExprNode,
    stmt_id: str,
    schema: LibrarySchema | None,
    statements: dict[str, Statement],
    is_final: bool,
    errors: list[OpenUIError],
    in_value_pos: bool = True,
) -> None:
    """Collect static parser errors (unknown-function, unknown-component, inline-reserved, literal arg checks)."""
    if node.kind == "array":
        for item in node.items:
            _validate_ast_statics(item, stmt_id, schema, statements, is_final, errors, in_value_pos=True)
        return
    if node.kind == "object":
        for _, v in node.entries:
            _validate_ast_statics(v, stmt_id, schema, statements, is_final, errors, in_value_pos=False)
        return
    if node.kind in ("unary", "binding_assign") and node.operand:
        _validate_ast_statics(node.operand, stmt_id, schema, statements, is_final, errors, in_value_pos=False)
        return
    if node.kind == "binary":
        if node.left:
            _validate_ast_statics(node.left, stmt_id, schema, statements, is_final, errors, in_value_pos=False)
        if node.right:
            _validate_ast_statics(node.right, stmt_id, schema, statements, is_final, errors, in_value_pos=False)
        return
    if node.kind == "ternary":
        if node.cond:
            _validate_ast_statics(node.cond, stmt_id, schema, statements, is_final, errors, in_value_pos=False)
        if node.when_true:
            _validate_ast_statics(node.when_true, stmt_id, schema, statements, is_final, errors, in_value_pos=False)
        if node.when_false:
            _validate_ast_statics(node.when_false, stmt_id, schema, statements, is_final, errors, in_value_pos=False)
        return
    if node.kind in ("member", "index"):
        if node.obj:
            _validate_ast_statics(node.obj, stmt_id, schema, statements, is_final, errors, in_value_pos=False)
        if node.index:
            _validate_ast_statics(node.index, stmt_id, schema, statements, is_final, errors, in_value_pos=False)
        return
    if node.kind != "call":
        return

    if node.is_func:
        is_known = (
            node.name in BUILTIN_FUNCTIONS
            or node.name in BUILTIN_ACTIONS
            or (schema is None and node.name in DEFAULT_CUSTOM_ACTIONS)
            or (schema is not None and (node.name in schema.functions or node.name in schema.actions))
        )
        if not is_known:
            errors.append(
                OpenUIError(
                    code="unknown-function",
                    statementId=stmt_id,
                    message=f"Unknown function @{node.name}",
                )
            )
            return

        if schema is not None and node.name in schema.functions:
            fspec = schema.functions[node.name]
            if len(node.args) > len(fspec.params):
                errors.append(
                    OpenUIError(
                        code="excess-args",
                        statementId=stmt_id,
                        message=f"@{node.name} received {len(node.args)} args, expected at most {len(fspec.params)}",
                    )
                )
            for idx, pspec in enumerate(fspec.params):
                if idx >= len(node.args):
                    if pspec.required and not pspec.has_default:
                        errors.append(
                            OpenUIError(
                                code="missing-required",
                                statementId=stmt_id,
                                path=f"/{pspec.name}",
                                message=f"missing required argument {pspec.name} in @{node.name}",
                            )
                        )
                    continue
                arg = node.args[idx]
                if arg.kind == "literal":
                    if arg.is_null and pspec.required and not pspec.has_default:
                        errors.append(
                            OpenUIError(
                                code="null-required",
                                statementId=stmt_id,
                                path=f"/{pspec.name}",
                                message=f"null required argument {pspec.name} in @{node.name}",
                            )
                        )
                    elif not arg.is_null and not _check_literal_against_schema(arg.value, pspec.schema, schema, is_final):
                        errors.append(
                            OpenUIError(
                                code="type-mismatch",
                                statementId=stmt_id,
                                path=f"/{pspec.name}",
                                message=f"type mismatch for {pspec.name} in @{node.name}",
                            )
                        )
        # Recurse into args (skip deferred @Each template or @Set/@Reset/@Run target)
        for idx, a in enumerate(node.args):
            if node.name == "Each" and idx == 2:
                _validate_ast_statics(a, stmt_id, schema, statements, is_final, errors, in_value_pos=True)
            elif node.name in ("Set", "Reset", "Run") and idx == 0:
                continue
            else:
                _validate_ast_statics(a, stmt_id, schema, statements, is_final, errors, in_value_pos=False)
        return

    # Non-@ Call: Action, Query, Mutation, or Component
    if node.name in ("Query", "Mutation"):
        if in_value_pos:
            errors.append(
                OpenUIError(
                    code="inline-reserved",
                    statementId=stmt_id,
                    message=f"{node.name} cannot appear inline in a value position",
                )
            )
        return

    if node.name == "Action":
        for a in node.args:
            _validate_ast_statics(a, stmt_id, schema, statements, is_final, errors, in_value_pos=True)
        return

    if schema is not None and node.name not in schema.components:
        errors.append(
            OpenUIError(
                code="unknown-component",
                statementId=stmt_id,
                component=node.name,
                message=f"Unknown component {node.name}",
            )
        )
        return

    for a in node.args:
        _validate_ast_statics(a, stmt_id, schema, statements, is_final, errors, in_value_pos=True)


def parse_program(
    raw_text: str,
    schema: LibrarySchema | None = None,
    is_final: bool = True,
) -> ParseResult:
    """Batch parse OpenUI Lang 1.0 source text (with optional LibrarySchema validation)."""
    stripped = strip_protocol_markers(raw_text or "")
    extracted = extract_fences(stripped)
    no_comments = strip_comments(extracted)
    closed, incomplete = auto_close(no_comments)

    tokens = tokenize(closed)
    raw_stmts = split_statements(tokens)

    statements: dict[str, Statement] = {}
    order: list[str] = []
    state_declarations: dict[str, ExprNode] = {}
    query_statements: list[Statement] = []
    mutation_statements: list[Statement] = []
    errors: list[OpenUIError] = []

    for rstmt in raw_stmts:
        ast = parse_expression_tokens(rstmt.tokens)
        stmt = _classify_statement(rstmt, ast)
        if stmt.name not in statements:
            order.append(stmt.name)
        statements[stmt.name] = stmt

    for name in order:
        st = statements[name]
        if st.kind == "state":
            state_declarations[name] = st.ast
        elif st.kind == "query":
            query_statements.append(st)
        elif st.kind == "mutation":
            mutation_statements.append(st)

    if is_final and not statements and no_comments.strip():
        errors.append(
            OpenUIError(
                code="parse-failed",
                message="Response text yielded no statements",
            )
        )

    # Query cycle detection
    cycle_queries = _detect_query_cycles(query_statements, statements)
    for qn in sorted(cycle_queries):
        errors.append(
            OpenUIError(
                code="query-cycle",
                statementId=qn,
                message=f"Query cycle detected involving {qn}",
            )
        )

    # Determine entry statement per Sec 2.2
    entry_id: str | None = None
    fallback_entry = False
    if "root" in statements:
        entry_id = "root"
    elif schema and schema.root:
        for name in order:
            st = statements[name]
            if st.kind == "value" and st.ast.kind == "call" and not st.ast.is_func and st.ast.name == schema.root:
                entry_id = name
                fallback_entry = True
                break
    elif not schema:
        for name in order:
            st = statements[name]
            if st.kind == "value" and st.ast.kind == "call" and not st.ast.is_func and st.ast.name in ("Card", "Stack", "Grid"):
                entry_id = name
                fallback_entry = True
                break

    if is_final and entry_id is None and statements:
        errors.append(
            OpenUIError(
                code="no-root",
                message="No usable root entry statement found",
            )
        )
    elif is_final and fallback_entry:
        errors.append(
            OpenUIError(
                code="no-root",
                statementId=entry_id,
                severity="warning",
                message=f"Missing `root` statement; using fallback `{entry_id}`",
            )
        )

    # Static validation per statement (skip unreachable? No, validate statements in order;
    # wait: Sec 2.3/8 validates parsed statements or reachable ones? Check!)
    for name in order:
        st = statements[name]
        if st.kind in ("query", "mutation"):
            for arg in st.ast.args:
                _validate_ast_statics(arg, name, schema, statements, is_final, errors, in_value_pos=False)
        else:
            in_val = True
            _validate_ast_statics(st.ast, name, schema, statements, is_final, errors, in_value_pos=in_val)

    # Reachability, unresolved refs, and orphans per Sec 2.3
    unresolved_set: set[str] = set()
    reachable_values: set[str] = set()

    def walk_reach(stmt_name: str, stack: set[str]) -> None:
        if stmt_name in stack:
            unresolved_set.add(stmt_name)
            return
        if stmt_name not in statements:
            unresolved_set.add(stmt_name)
            return
        st = statements[stmt_name]
        if st.kind == "value":
            reachable_values.add(stmt_name)
        next_stack = stack | {stmt_name}
        for ref in _collect_refs(st.ast):
            walk_reach(ref, next_stack)

    if entry_id is not None:
        walk_reach(entry_id, set())

    # Query and mutation args are also reachable
    for st in query_statements + mutation_statements:
        for ref in _collect_refs(st.ast):
            walk_reach(ref, {st.name})

    orphans: list[str] = []
    if entry_id is not None:
        for name in order:
            if statements[name].kind == "value" and name not in reachable_values:
                orphans.append(name)

    return ParseResult(
        statements=statements,
        order=order,
        entry_id=entry_id,
        fallback_entry=fallback_entry,
        state_declarations=state_declarations,
        query_statements=query_statements,
        mutation_statements=mutation_statements,
        unresolved=sorted(unresolved_set),
        orphans=orphans,
        errors=errors,
        incomplete=incomplete,
        schema=schema,
    )


class StreamingParser:
    """Sec 4 compliant incremental streaming OpenUI Lang 1.0 parser."""

    def __init__(self, schema: LibrarySchema | None = None):
        self.schema = schema
        self.buffer = ""
        self.finished = False
        self._last_result: ParseResult | None = None
        self._completed_prefix = ""
        self._completed_stmts: dict[str, Statement] = {}

    def push(self, chunk: str, is_final: bool = False) -> ParseResult:
        if chunk:
            self.buffer += chunk
        if is_final:
            self.finished = True
            self._last_result = parse_program(self.buffer, schema=self.schema, is_final=True)
            return self._last_result

        # While streaming: enforce Sec 4 rule 3 (pending incomplete statement never overwrites completed one)
        stripped = strip_protocol_markers(self.buffer)
        extracted = extract_fences(stripped)
        no_comments = strip_comments(extracted)

        # Find completed statements prefix (up to last newline where everything before has balanced brackets & no open ternary)
        closed_full, incomplete = auto_close(no_comments)
        if not incomplete:
            self._last_result = parse_program(self.buffer, schema=self.schema, is_final=False)
            return self._last_result

        # Parse prefix without the trailing incomplete tail first to preserve completed definitions
        last_nl = no_comments.rfind("\n")
        if last_nl != -1:
            prefix_text = no_comments[: last_nl + 1]
            _, prefix_inc = auto_close(prefix_text)
            if not prefix_inc:
                prefix_res = parse_program(prefix_text, schema=self.schema, is_final=False)
                full_res = parse_program(self.buffer, schema=self.schema, is_final=False)
                # Sec 4 Rule 3: if pending tail redefined a statement already completed in prefix, restore completed one
                for name, prev_stmt in prefix_res.statements.items():
                    if name in full_res.statements:
                        # Check if tail actually touched `name`
                        tail = no_comments[last_nl + 1 :].lstrip()
                        if tail.startswith(name + " ") or tail.startswith(name + "="):
                            full_res.statements[name] = prev_stmt
                            if prev_stmt.kind == "state":
                                full_res.state_declarations[name] = prev_stmt.ast
                self._last_result = full_res
                return full_res

        self._last_result = parse_program(self.buffer, schema=self.schema, is_final=False)
        return self._last_result

    def finish(self) -> ParseResult:
        return self.push("", is_final=True)
