"""OpenUI Lang 1.0 evaluator, built-ins, reactive state store, validation recovery, and serializer."""

from __future__ import annotations

import functools
import math
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Callable

from .parser import (
    BUILTIN_ACTIONS,
    BUILTIN_FUNCTIONS,
    ExprNode,
    LibrarySchema,
    OpenUIError,
    ParseResult,
    PropSpec,
    _check_literal_against_schema,
    _is_action_schema,
    _is_component_only_schema,
)

_UNRESOLVED = object()


@dataclass
class ElementNode:
    type_name: str
    props: dict[str, Any]
    ordered_args: list[Any] = field(default_factory=list)
    bindings: dict[str, str] = field(default_factory=dict)
    statement_id: str | None = None


@dataclass
class BindingRef:
    target: str


@dataclass
class ActionStep:
    type: str  # "Set" | "Reset" | "Run" | "ToAssistant" | "OpenUrl" | "Custom"
    target: str | None = None
    targets: list[str] = field(default_factory=list)
    value_ast: ExprNode | None = None
    value: Any = None
    message: str = ""
    context: Any = None
    url: str = ""
    name: str = ""
    params: dict[str, Any] = field(default_factory=dict)
    ordered_args: list[Any] = field(default_factory=list)


@dataclass
class ActionValue:
    steps: list[ActionStep]


@dataclass
class EvaluationResult:
    root: ElementNode | None
    state: dict[str, Any]
    state_defaults: dict[str, Any]
    errors: list[OpenUIError]
    unresolved: list[str]
    orphans: list[str]
    incomplete: bool


def to_number(v: Any) -> float | int:
    if isinstance(v, bool):
        return 1 if v else 0
    if isinstance(v, (int, float)):
        if math.isnan(v) or math.isinf(v):
            return 0
        return v
    if isinstance(v, str):
        s = v.strip()
        if s == "":
            return 0
        try:
            f = float(s)
            if math.isnan(f) or math.isinf(f):
                return 0
            return int(f) if f.is_integer() else f
        except ValueError:
            return 0
    return 0


def _num_str(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def is_truthy(v: Any) -> bool:
    if v is None or v is False or v == 0 or v == "":
        return False
    return True


def loose_eq(a: Any, b: Any) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    if isinstance(a, bool):
        return loose_eq(1 if a else 0, b)
    if isinstance(b, bool):
        return loose_eq(a, 1 if b else 0)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return float(a) == float(b)
    if isinstance(a, (int, float)) and isinstance(b, str):
        s = b.strip()
        if s == "":
            return a == 0
        try:
            return float(a) == float(s)
        except ValueError:
            return False
    if isinstance(a, str) and isinstance(b, (int, float)):
        return loose_eq(b, a)
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    return a is b


def _locale_cmp(sa: str, sb: str) -> int:
    """Case- and diacritic-aware collation matching ECMAScript localeCompare."""
    def strip_accents(s: str) -> str:
        return "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")

    ba, bb = strip_accents(sa).lower(), strip_accents(sb).lower()
    if ba != bb:
        return -1 if ba < bb else 1
    la, lb = sa.lower(), sb.lower()
    if la != lb:
        return -1 if la < lb else 1
    if sa != sb:
        # lowercase before uppercase in default localeCompare
        return -1 if sa > sb else 1
    return 0


def _eval_field_path(obj: Any, path: Any) -> Any:
    if path is None or path == "":
        return obj
    cur = obj
    for part in str(path).split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def _value_matches_schema(
    val: Any, pschema: dict[str, Any], schema: LibrarySchema, is_final: bool
) -> bool:
    if val is None or val is _UNRESOLVED:
        return False
    if isinstance(val, BindingRef):
        return True
    if isinstance(val, ActionValue):
        return _is_action_schema(pschema, schema)
    if isinstance(val, ElementNode):
        if "$ref" in pschema:
            ref = pschema["$ref"].split("/")[-1]
            return ref in schema.components
        if "anyOf" in pschema:
            return any(
                "$ref" in o and o["$ref"].split("/")[-1] in schema.components
                for o in pschema["anyOf"]
            )
        return False
    if _is_component_only_schema(pschema, schema):
        return False
    if pschema.get("type") == "array":
        return isinstance(val, list)
    return _check_literal_against_schema(val, pschema, schema, is_final)


def _check_runtime_type(val: Any, pschema: dict[str, Any]) -> bool:
    ptype = pschema.get("type")
    if "enum" in pschema:
        return val in pschema["enum"]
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


def evaluate_program(
    parsed: ParseResult,
    state_store: dict[str, Any] | None = None,
    query_resolver: Callable[[str, dict[str, Any]], Any] | None = None,
    mutation_states: dict[str, dict[str, Any]] | None = None,
    custom_functions: dict[str, Callable[..., Any]] | None = None,
    is_final: bool = True,
) -> EvaluationResult:
    """Evaluate a parsed OpenUI Lang 1.0 program with full schema recovery."""
    schema = parsed.schema
    custom_fns = custom_functions or {}
    runtime_errors: list[OpenUIError] = list(parsed.errors)
    seen_err_keys: set[tuple[str, str | None, str | None]] = {
        (e.code, e.statementId, e.path) for e in runtime_errors
    }

    def add_error(err: OpenUIError) -> None:
        key = (err.code, err.statementId, err.path)
        if key not in seen_err_keys or err.code == "type-mismatch":
            seen_err_keys.add(key)
            runtime_errors.append(err)

    store: dict[str, Any] = dict(state_store) if state_store is not None else {}
    state_defaults: dict[str, Any] = {}
    mut_map = mutation_states or {}

    cache: dict[str, Any] = {}
    visiting: set[str] = set()

    def eval_expr(node: ExprNode | None, env: dict[str, Any], stmt_id: str, in_array: bool = False) -> Any:
        if node is None:
            return None

        k = node.kind
        if k == "literal":
            return node.value

        if k == "ref":
            if node.name in env:
                return env[node.name]
            if node.name.startswith("$"):
                return store.get(node.name)
            res = eval_statement_ref(node.name)
            if not in_array and res is _UNRESOLVED:
                return None
            return res

        if k == "binding_assign":
            if node.target not in store and node.operand is not None:
                store[node.target] = eval_expr(node.operand, env, stmt_id)
            return BindingRef(target=node.target)

        if k == "array":
            out: list[Any] = []
            for item in node.items:
                v = eval_expr(item, env, stmt_id, in_array=True)
                if v is _UNRESOLVED:
                    continue
                out.append(v)
            return out

        if k == "object":
            out_obj: dict[str, Any] = {}
            for key, vnode in node.entries:
                v = eval_expr(vnode, env, stmt_id)
                out_obj[key] = None if v is _UNRESOLVED else v
            return out_obj

        if k == "member":
            obj = eval_expr(node.obj, env, stmt_id)
            if obj is _UNRESOLVED or obj is None:
                return None
            if isinstance(obj, ElementNode):
                return None
            if isinstance(obj, list):
                if node.field_name == "length":
                    return len(obj)
                plucked: list[Any] = []
                is_digit_key = node.field_name.isdigit()
                for item in obj:
                    if isinstance(item, dict):
                        plucked.append(item.get(node.field_name))
                    elif isinstance(item, list) and is_digit_key:
                        idx_num = int(node.field_name)
                        plucked.append(item[idx_num] if 0 <= idx_num < len(item) else None)
                    else:
                        plucked.append(None)
                return plucked
            if isinstance(obj, dict):
                return obj.get(node.field_name)
            return None

        if k == "index":
            obj = eval_expr(node.obj, env, stmt_id)
            idx = eval_expr(node.index, env, stmt_id)
            if obj is _UNRESOLVED or idx is _UNRESOLVED or obj is None or idx is None:
                return None
            if isinstance(obj, list) and isinstance(idx, (int, float)) and not isinstance(idx, bool):
                ii = int(idx)
                return obj[ii] if 0 <= ii < len(obj) else None
            if isinstance(obj, dict):
                return obj.get(str(idx))
            return None

        if k == "unary":
            v = eval_expr(node.operand, env, stmt_id)
            if v is _UNRESOLVED:
                v = None
            if node.op == "!":
                return not is_truthy(v)
            if node.op == "-":
                n = to_number(v)
                return -n if n != 0 else 0
            return v

        if k == "binary":
            op = node.op
            if op == "&&":
                l = eval_expr(node.left, env, stmt_id)
                if l is _UNRESOLVED:
                    l = None
                return eval_expr(node.right, env, stmt_id) if is_truthy(l) else l
            if op == "||":
                l = eval_expr(node.left, env, stmt_id)
                if l is _UNRESOLVED:
                    l = None
                return l if is_truthy(l) else eval_expr(node.right, env, stmt_id)

            l = eval_expr(node.left, env, stmt_id)
            r = eval_expr(node.right, env, stmt_id)
            if l is _UNRESOLVED:
                l = None
            if r is _UNRESOLVED:
                r = None

            if op == "+":
                if isinstance(l, str) or isinstance(r, str):
                    ls = "" if l is None else _num_str(l)
                    rs = "" if r is None else _num_str(r)
                    return ls + rs
                res = to_number(l) + to_number(r)
                return int(res) if isinstance(res, float) and res.is_integer() else res
            if op == "-":
                res = to_number(l) - to_number(r)
                return int(res) if isinstance(res, float) and res.is_integer() else res
            if op == "*":
                res = to_number(l) * to_number(r)
                return int(res) if isinstance(res, float) and res.is_integer() else res
            if op == "/":
                d = to_number(r)
                if d == 0:
                    return 0
                res = to_number(l) / d
                return int(res) if isinstance(res, float) and res.is_integer() else res
            if op == "%":
                d = to_number(r)
                return 0 if d == 0 else to_number(l) % d
            if op == "==":
                return loose_eq(l, r)
            if op == "!=":
                return not loose_eq(l, r)
            if op == ">":
                return to_number(l) > to_number(r)
            if op == "<":
                return to_number(l) < to_number(r)
            if op == ">=":
                return to_number(l) >= to_number(r)
            if op == "<=":
                return to_number(l) <= to_number(r)

        if k == "ternary":
            c = eval_expr(node.cond, env, stmt_id)
            if c is _UNRESOLVED:
                c = None
            branch = node.when_true if is_truthy(c) else node.when_false
            return eval_expr(branch, env, stmt_id, in_array=in_array)

        if k == "call":
            if node.is_func:
                return eval_at_call(node, env, stmt_id)
            if node.name == "Action":
                return eval_action_wrapper(node, env, stmt_id)
            if node.name in ("Query", "Mutation"):
                return _UNRESOLVED if in_array else None
            return eval_component_call(node, env, stmt_id, in_array=in_array)

        return None

    def eval_action_wrapper(node: ExprNode, env: dict[str, Any], stmt_id: str) -> ActionValue:
        steps: list[ActionStep] = []
        if node.args:
            arr = eval_expr(node.args[0], env, stmt_id)
            if isinstance(arr, list):
                for item in arr:
                    if isinstance(item, ActionValue):
                        steps.extend(item.steps)
        return ActionValue(steps=steps)

    def eval_at_call(node: ExprNode, env: dict[str, Any], stmt_id: str) -> Any:
        name = node.name
        args = node.args

        # Built-in Actions
        if name == "Set":
            target = args[0].name if args and args[0].kind == "ref" else ""
            val_ast = args[1] if len(args) > 1 else None
            val = eval_expr(val_ast, env, stmt_id) if val_ast else None
            return ActionValue(
                steps=[ActionStep(type="Set", target=target, value_ast=val_ast, value=val)]
            )
        if name == "Reset":
            targets = [a.name for a in args if a.kind == "ref"]
            return ActionValue(steps=[ActionStep(type="Reset", targets=targets)])
        if name == "Run":
            target = args[0].name if args and args[0].kind == "ref" else ""
            return ActionValue(steps=[ActionStep(type="Run", target=target)])
        if name == "ToAssistant":
            msg = eval_expr(args[0], env, stmt_id) if args else ""
            ctx = eval_expr(args[1], env, stmt_id) if len(args) > 1 else None
            return ActionValue(
                steps=[ActionStep(type="ToAssistant", message="" if msg is None else str(msg), context=ctx)]
            )
        if name == "OpenUrl":
            url = eval_expr(args[0], env, stmt_id) if args else ""
            return ActionValue(steps=[ActionStep(type="OpenUrl", url="" if url is None else str(url))])

        # Built-in Pure Functions
        if name == "Count":
            arr = eval_expr(args[0], env, stmt_id) if args else None
            return len(arr) if isinstance(arr, list) else 0
        if name == "First":
            arr = eval_expr(args[0], env, stmt_id) if args else None
            return arr[0] if isinstance(arr, list) and arr else None
        if name == "Last":
            arr = eval_expr(args[0], env, stmt_id) if args else None
            return arr[-1] if isinstance(arr, list) and arr else None
        if name == "Sum":
            arr = eval_expr(args[0], env, stmt_id) if args else None
            if not isinstance(arr, list):
                return 0
            total = sum(to_number(x) for x in arr)
            return int(total) if isinstance(total, float) and total.is_integer() else total
        if name == "Avg":
            arr = eval_expr(args[0], env, stmt_id) if args else None
            if not isinstance(arr, list) or not arr:
                return 0
            res = sum(to_number(x) for x in arr) / len(arr)
            return int(res) if res.is_integer() else res
        if name == "Min":
            arr = eval_expr(args[0], env, stmt_id) if args else None
            if not isinstance(arr, list) or not arr:
                return 0
            return min(to_number(x) for x in arr)
        if name == "Max":
            arr = eval_expr(args[0], env, stmt_id) if args else None
            if not isinstance(arr, list) or not arr:
                return 0
            return max(to_number(x) for x in arr)
        if name == "Filter":
            arr = eval_expr(args[0], env, stmt_id) if args else None
            if not isinstance(arr, list):
                return []
            fld = eval_expr(args[1], env, stmt_id) if len(args) > 1 else ""
            op = eval_expr(args[2], env, stmt_id) if len(args) > 2 else "=="
            if op is None:
                op = "=="
            target = eval_expr(args[3], env, stmt_id) if len(args) > 3 else None
            out = []
            for item in arr:
                val = _eval_field_path(item, fld)
                match = False
                if op == "==":
                    match = loose_eq(val, target)
                elif op == "!=":
                    match = not loose_eq(val, target)
                elif op == ">":
                    match = to_number(val) > to_number(target)
                elif op == "<":
                    match = to_number(val) < to_number(target)
                elif op == ">=":
                    match = to_number(val) >= to_number(target)
                elif op == "<=":
                    match = to_number(val) <= to_number(target)
                elif op == "contains":
                    if target is None or target == "":
                        match = True
                    else:
                        match = str(target) in ("" if val is None else str(val))
                if match:
                    out.append(item)
            return out
        if name == "Sort":
            arr = eval_expr(args[0], env, stmt_id) if args else None
            if not isinstance(arr, list):
                return arr
            fld = eval_expr(args[1], env, stmt_id) if len(args) > 1 else ""
            direction = eval_expr(args[2], env, stmt_id) if len(args) > 2 else "asc"
            desc = direction == "desc"

            def cmp_items(a: Any, b: Any) -> int:
                va = _eval_field_path(a, fld)
                vb = _eval_field_path(b, fld)
                na = _try_parse_num(va)
                nb = _try_parse_num(vb)
                if na is not None and nb is not None:
                    c = -1 if na < nb else (1 if na > nb else 0)
                else:
                    sa = "" if va is None else str(va)
                    sb = "" if vb is None else str(vb)
                    c = _locale_cmp(sa, sb)
                return -c if desc else c

            return sorted(arr, key=functools.cmp_to_key(cmp_items))
        if name == "Round":
            val = eval_expr(args[0], env, stmt_id) if args else 0
            dec = int(to_number(eval_expr(args[1], env, stmt_id) if len(args) > 1 else 0))

            def _round_js(x: Any) -> int | float:
                factor = 10**dec
                r = math.floor(to_number(x) * factor + 0.5) / factor
                return int(r) if dec <= 0 or (isinstance(r, float) and r.is_integer()) else r

            return _map_nested_num(val, _round_js)
        if name == "Abs":
            val = eval_expr(args[0], env, stmt_id) if args else 0
            return _map_nested_num(val, lambda x: abs(to_number(x)))
        if name == "Floor":
            val = eval_expr(args[0], env, stmt_id) if args else 0
            return _map_nested_num(val, lambda x: math.floor(to_number(x)))
        if name == "Ceil":
            val = eval_expr(args[0], env, stmt_id) if args else 0
            return _map_nested_num(val, lambda x: math.ceil(to_number(x)))
        if name == "Each":
            arr = eval_expr(args[0], env, stmt_id) if args else None
            var_name = eval_expr(args[1], env, stmt_id) if len(args) > 1 else None
            tpl = args[2] if len(args) > 2 else None
            if not isinstance(arr, list) or not isinstance(var_name, str) or tpl is None:
                return []
            out = []
            for item in arr:
                child_env = dict(env)
                child_env[var_name] = item
                rendered = eval_expr(tpl, child_env, stmt_id, in_array=True)
                if rendered is not _UNRESOLVED:
                    out.append(rendered)
            return out

        # Custom Action from schema
        if schema and name in schema.actions:
            aspec = schema.actions[name]
            eval_args = [eval_expr(a, env, stmt_id) for a in args]
            params: dict[str, Any] = {}
            ordered: list[Any] = []
            for idx, pspec in enumerate(aspec.params):
                v = eval_args[idx] if idx < len(eval_args) else None
                if v is _UNRESOLVED:
                    v = None
                if v is None and pspec.has_default:
                    v = pspec.default
                if v is None and pspec.required:
                    return ActionValue(steps=[])
                if v is not None and not _check_runtime_type(v, pspec.schema):
                    if args[idx].kind != "literal":
                        add_error(
                            OpenUIError(
                                code="runtime-error",
                                statementId=stmt_id,
                                source="runtime",
                                message=f"Invalid runtime argument {pspec.name} for @{name}",
                            )
                        )
                    return ActionValue(steps=[])
                params[pspec.name] = v
                ordered.append(v)
            return ActionValue(
                steps=[ActionStep(type="Custom", name=name, params=params, ordered_args=ordered)]
            )

        # Custom Function from schema + custom_fns
        if schema and name in schema.functions:
            fspec = schema.functions[name]
            fn = custom_fns.get(name)
            if fn is None:
                return None
            eval_args = [eval_expr(a, env, stmt_id) for a in args]
            kwargs: dict[str, Any] = {}
            for idx, pspec in enumerate(fspec.params):
                v = eval_args[idx] if idx < len(eval_args) else None
                if v is _UNRESOLVED:
                    v = None
                if v is None:
                    if pspec.has_default:
                        v = pspec.default
                    elif pspec.required:
                        return None
                elif not _check_runtime_type(v, pspec.schema):
                    if idx < len(args) and args[idx].kind != "literal":
                        add_error(
                            OpenUIError(
                                code="runtime-error",
                                statementId=stmt_id,
                                source="runtime",
                                message=f"Invalid runtime argument {pspec.name} for @{name}",
                            )
                        )
                    if pspec.has_default:
                        v = pspec.default
                    elif pspec.required:
                        return None
                    else:
                        v = None
                kwargs[pspec.name] = v
            try:
                return fn(**kwargs)
            except Exception as exc:
                add_error(
                    OpenUIError(
                        code="runtime-error",
                        statementId=stmt_id,
                        source="runtime",
                        message=str(exc),
                    )
                )
                return None

        # Built-in custom actions when running without an external fixture schema
        if schema is None and name in ("DrillDown", "CopyToClipboard"):
            eval_args = [eval_expr(a, env, stmt_id) for a in args]
            return ActionValue(
                steps=[ActionStep(type="Custom", name=name, ordered_args=eval_args)]
            )

        # Unknown function without schema -> null
        if not schema and name in custom_fns:
            try:
                return custom_fns[name](*[eval_expr(a, env, stmt_id) for a in args])
            except Exception:
                return None
        return None

    def eval_component_call(
        node: ExprNode, env: dict[str, Any], stmt_id: str, in_array: bool = False
    ) -> Any:
        if schema is not None and node.name not in schema.components:
            return _UNRESOLVED

        if schema is None:
            eval_args: list[Any] = []
            bindings: dict[str, str] = {}
            props: dict[str, Any] = {}
            for idx, arg in enumerate(node.args):
                if arg.kind == "ref" and arg.name.startswith("$"):
                    bindings[str(idx)] = arg.name
                v = eval_expr(arg, env, stmt_id)
                if v is _UNRESOLVED:
                    v = None
                eval_args.append(v)
                props[f"arg{idx}"] = v
            return ElementNode(
                type_name=node.name,
                props=props,
                ordered_args=eval_args,
                bindings=bindings,
                statement_id=stmt_id,
            )

        cspec = schema.components[node.name]
        if len(node.args) > len(cspec.props):
            add_error(
                OpenUIError(
                    code="excess-args",
                    statementId=stmt_id,
                    component=node.name,
                    message=f"{node.name} received {len(node.args)} args, expected at most {len(cspec.props)}",
                )
            )

        props_out: dict[str, Any] = {}
        ordered_out: list[Any] = []
        bindings_out: dict[str, str] = {}

        for idx, pspec in enumerate(cspec.props):
            if idx >= len(node.args):
                if pspec.required:
                    if pspec.has_default:
                        props_out[pspec.name] = pspec.default
                        ordered_out.append(pspec.default)
                    else:
                        if is_final:
                            add_error(
                                OpenUIError(
                                    code="missing-required",
                                    statementId=stmt_id,
                                    component=node.name,
                                    path=f"/{pspec.name}",
                                    message=f'missing required field "/{pspec.name}"',
                                )
                            )
                        return _UNRESOLVED
                continue

            arg_node = node.args[idx]
            if pspec.bindable and arg_node.kind == "ref" and arg_node.name.startswith("$"):
                bindings_out[pspec.name] = arg_node.name
                val: Any = BindingRef(target=arg_node.name)
            else:
                val = eval_expr(arg_node, env, stmt_id, in_array=False)

            if val is _UNRESOLVED:
                # Unresolved reference
                if pspec.required:
                    if pspec.has_default:
                        props_out[pspec.name] = pspec.default
                        ordered_out.append(pspec.default)
                    else:
                        if is_final:
                            add_error(
                                OpenUIError(
                                    code="null-required",
                                    statementId=stmt_id,
                                    component=node.name,
                                    path=f"/{pspec.name}",
                                    message=f'null required field "/{pspec.name}"',
                                )
                            )
                        return _UNRESOLVED
                continue

            if val is None:
                if pspec.required:
                    if pspec.has_default:
                        props_out[pspec.name] = pspec.default
                        ordered_out.append(pspec.default)
                    else:
                        # Only report null-required if literal null or at stream end
                        if arg_node.is_null or is_final:
                            add_error(
                                OpenUIError(
                                    code="null-required",
                                    statementId=stmt_id,
                                    component=node.name,
                                    path=f"/{pspec.name}",
                                    message=f'null required field "/{pspec.name}"',
                                )
                            )
                        return _UNRESOLVED
                continue

            # Validate array items against items schema if component slot
            if pspec.schema.get("type") == "array" and isinstance(val, list):
                item_schema = pspec.schema.get("items")
                if isinstance(item_schema, dict) and _is_component_only_schema(item_schema, schema):
                    cleaned = []
                    for elem in val:
                        if elem is None:
                            cleaned.append(None)
                        elif _value_matches_schema(elem, item_schema, schema, is_final):
                            cleaned.append(elem)
                        else:
                            add_error(
                                OpenUIError(
                                    code="type-mismatch",
                                    statementId=stmt_id,
                                    component=node.name,
                                    path=f"/{pspec.name}",
                                    message=f"Invalid element in component array /{pspec.name}",
                                )
                            )
                    val = cleaned

            if not _value_matches_schema(val, pspec.schema, schema, is_final):
                add_error(
                    OpenUIError(
                        code="type-mismatch",
                        statementId=stmt_id,
                        component=node.name,
                        path=f"/{pspec.name}",
                        message=f'type mismatch at "/{pspec.name}"',
                    )
                )
                if pspec.has_default:
                    props_out[pspec.name] = pspec.default
                    ordered_out.append(pspec.default)
                elif pspec.required:
                    return _UNRESOLVED
                continue

            props_out[pspec.name] = val
            ordered_out.append(val)

        return ElementNode(
            type_name=node.name,
            props=props_out,
            ordered_args=ordered_out,
            bindings=bindings_out,
            statement_id=stmt_id,
        )

    def eval_statement_ref(name: str) -> Any:
        if name in cache:
            return cache[name]
        stmt = parsed.statements.get(name)
        if stmt is None or name in visiting:
            return _UNRESOLVED
        if stmt.kind == "state":
            return store.get(name)
        if stmt.kind == "query":
            args_val = eval_expr(stmt.ast.args[1], {}, name) if len(stmt.ast.args) > 1 else {}
            tool_name = eval_expr(stmt.ast.args[0], {}, name) if stmt.ast.args else ""
            if query_resolver and isinstance(tool_name, str):
                res = query_resolver(tool_name, args_val if isinstance(args_val, dict) else {})
                if res is not None:
                    cache[name] = res
                    return res
            defaults = eval_expr(stmt.ast.args[2], {}, name) if len(stmt.ast.args) > 2 else None
            cache[name] = defaults
            return defaults
        if stmt.kind == "mutation":
            mstate = mut_map.get(name, {"status": "idle", "data": None, "error": None})
            cache[name] = mstate
            return mstate

        visiting.add(name)
        val = eval_expr(stmt.ast, {}, name)
        visiting.discard(name)
        cache[name] = val
        return val

    # Initialize state declarations in statement order (Sec 5.1)
    from .parser import _collect_state_vars

    for stmt_name in parsed.order:
        st = parsed.statements[stmt_name]
        if st.kind == "state":
            default_val = eval_expr(st.ast, {}, stmt_name)
            if default_val is _UNRESOLVED:
                default_val = None
            state_defaults[stmt_name] = default_val
            if stmt_name not in store:
                store[stmt_name] = default_val

    # Sec 5.1: undeclared $var referenced anywhere auto-declares as null
    for stmt_name in parsed.order:
        for svar in sorted(_collect_state_vars(parsed.statements[stmt_name].ast)):
            if svar not in state_defaults:
                state_defaults[svar] = None
            if svar not in store:
                store[svar] = None

    root_node: ElementNode | None = None
    if parsed.entry_id is not None:
        raw_root = eval_statement_ref(parsed.entry_id)
        if isinstance(raw_root, ElementNode):
            root_node = raw_root
        elif is_final and not parsed.fallback_entry:
            # Sec 2.2: `root` exists, but evaluates to non-component -> fatal no-root
            add_error(
                OpenUIError(
                    code="no-root",
                    statementId=parsed.entry_id,
                    source="runtime",
                    message="`root` did not evaluate to a component",
                )
            )

    return EvaluationResult(
        root=root_node,
        state=store,
        state_defaults=state_defaults,
        errors=runtime_errors,
        unresolved=parsed.unresolved,
        orphans=parsed.orphans,
        incomplete=parsed.incomplete,
    )


def _try_parse_num(v: Any) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return None
        try:
            return float(s)
        except ValueError:
            return None
    return None


def _map_nested_num(val: Any, fn: Callable[[Any], Any]) -> Any:
    if isinstance(val, list):
        return [_map_nested_num(x, fn) for x in val]
    return fn(val)


def serialize_tree(root: ElementNode | None, schema: LibrarySchema | None = None) -> str:
    """Serialize an evaluated ElementNode tree back to OpenUI Lang 1.0 (Sec 9.2)."""
    if root is None:
        return ""
    import json

    stmts: list[str] = []
    counter = 0

    def ser_val(v: Any) -> str:
        nonlocal counter
        if v is None:
            return "null"
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, (int, float)):
            return _num_str(v)
        if isinstance(v, str):
            return json.dumps(v)
        if isinstance(v, BindingRef):
            return v.target
        if isinstance(v, ActionValue):
            parts = []
            for st in v.steps:
                if st.type == "Set":
                    parts.append(f"@Set({st.target}, {ser_val(st.value)})")
                elif st.type == "Reset":
                    parts.append(f"@Reset({', '.join(st.targets)})")
                elif st.type == "Run":
                    parts.append(f"@Run({st.target})")
                elif st.type == "ToAssistant":
                    if st.context is not None:
                        parts.append(f"@ToAssistant({json.dumps(st.message)}, {ser_val(st.context)})")
                    else:
                        parts.append(f"@ToAssistant({json.dumps(st.message)})")
                elif st.type == "OpenUrl":
                    parts.append(f"@OpenUrl({json.dumps(st.url)})")
                else:
                    args_s = ", ".join(ser_val(a) for a in st.ordered_args)
                    parts.append(f"@{st.name}({args_s})")
            if len(parts) == 1:
                return parts[0]
            return f"Action([{', '.join(parts)}])"
        if isinstance(v, list):
            return "[" + ", ".join(ser_val(x) for x in v) + "]"
        if isinstance(v, dict):
            entries = []
            for k, dv in v.items():
                key_s = k if re.match(r"^[a-zA-Z_][a-zA-Z0-9_]*$", str(k)) else json.dumps(str(k))
                entries.append(f"{key_s}: {ser_val(dv)}")
            return "{" + ", ".join(entries) + "}"
        if isinstance(v, ElementNode):
            return ser_element(v, is_root=False)
        return "null"

    def ser_element(el: ElementNode, is_root: bool) -> str:
        nonlocal counter
        if schema and el.type_name in schema.components:
            prop_names = [p.name for p in schema.components[el.type_name].props]
            raw_args = [el.props.get(pn) for pn in prop_names]
        else:
            raw_args = list(el.ordered_args)
        while raw_args and raw_args[-1] is None:
            raw_args.pop()
        args_str = ", ".join(ser_val(a) for a in raw_args)
        call_str = f"{el.type_name}({args_str})"
        if is_root:
            stmts.insert(0, f"root = {call_str}")
            return "root"
        counter += 1
        var_name = f"el{counter}"
        stmts.append(f"{var_name} = {call_str}")
        return var_name

    ser_element(root, is_root=True)
    return "\n".join(stmts)
