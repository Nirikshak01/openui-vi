"""Safe AST math & polynomial solver with step-by-step explanations and plot coordinates."""

from __future__ import annotations

import ast
import math
import re
from typing import Any

_SAFE_FUNCS: dict[str, Any] = {
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "sinh": math.sinh,
    "cosh": math.cosh,
    "tanh": math.tanh,
    "sqrt": math.sqrt,
    "exp": math.exp,
    "log": math.log,
    "log10": math.log10,
    "abs": abs,
    "floor": math.floor,
    "ceil": math.ceil,
    "pi": math.pi,
    "e": math.e,
}


def _normalize_expr(expr: str) -> str:
    s = expr.strip().replace("^", "**")
    # Insert implicit multiplication: 6x -> 6*x, 2(x+1) -> 2*(x+1), x(x+1) -> x*(x+1)
    s = re.sub(r"(\d)\s*([a-zA-Z(])", r"\1*\2", s)
    s = re.sub(r"(\))\s*([a-zA-Z0-9(])", r"\1*\2", s)
    return s


def _eval_ast(node: ast.AST, x_val: float = 0.0) -> float:
    if isinstance(node, ast.Expression):
        return _eval_ast(node.body, x_val)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id == "x":
            return x_val
        if node.id in _SAFE_FUNCS and isinstance(_SAFE_FUNCS[node.id], (int, float)):
            return float(_SAFE_FUNCS[node.id])
        raise ValueError(f"Unknown symbol: {node.id}")
    if isinstance(node, ast.UnaryOp):
        v = _eval_ast(node.operand, x_val)
        if isinstance(node.op, ast.USub):
            return -v
        if isinstance(node.op, ast.UAdd):
            return v
    if isinstance(node, ast.BinOp):
        l = _eval_ast(node.left, x_val)
        r = _eval_ast(node.right, x_val)
        if isinstance(node.op, ast.Add):
            return l + r
        if isinstance(node.op, ast.Sub):
            return l - r
        if isinstance(node.op, ast.Mult):
            return l * r
        if isinstance(node.op, ast.Div):
            return l / r
        if isinstance(node.op, ast.Pow):
            return l**r
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        fn = _SAFE_FUNCS.get(node.func.id)
        if callable(fn) and len(node.args) == 1:
            return float(fn(_eval_ast(node.args[0], x_val)))
    raise ValueError("Unsupported math expression")


def _fmt_num(v: float) -> str:
    if abs(v) < 1e-10:
        return "0"
    if abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    return f"{v:.4f}".rstrip("0").rstrip(".")


def _extract_poly_coeffs(tree: ast.Expression) -> list[float] | None:
    """Try extracting [c0, c1, c2, c3] for polynomial up to degree 3 via finite differences."""
    try:
        vals = [_eval_ast(tree, float(x)) for x in (-1, 0, 1, 2, 3)]
    except Exception:
        return None
    # Verify polynomial degree <= 3 using 4th difference == 0
    d1 = [vals[i + 1] - vals[i] for i in range(4)]
    d2 = [d1[i + 1] - d1[i] for i in range(3)]
    d3 = [d2[i + 1] - d2[i] for i in range(2)]
    d4 = d3[1] - d3[0]
    if abs(d4) > 1e-7:
        return None
    # Also check non-integer x=0.5 to avoid trig/exp false positives
    c0 = vals[1]  # f(0)
    a3 = d3[0] / 6.0
    # f(x) = a3*x^3 + a2*x^2 + a1*x + c0
    # f(1) - c0 - a3 = a2 + a1
    # f(-1) - c0 + a3 = a2 - a1
    s_plus = vals[2] - c0 - a3
    s_minus = vals[0] - c0 + a3
    a2 = (s_plus + s_minus) / 2.0
    a1 = (s_plus - s_minus) / 2.0
    try:
        check = a3 * (0.5**3) + a2 * (0.5**2) + a1 * 0.5 + c0
        if abs(check - _eval_ast(tree, 0.5)) > 1e-6:
            return None
    except Exception:
        return None
    return [c0, a1, a2, a3]


def _find_real_roots_numeric(tree: ast.Expression, x_min: float, x_max: float, steps: int = 400) -> list[float]:
    roots: list[float] = []
    dx = (x_max - x_min) / steps

    def f(x: float) -> float:
        return _eval_ast(tree, x)

    prev_x = x_min
    try:
        prev_y = f(prev_x)
    except Exception:
        prev_y = float("nan")

    for i in range(1, steps + 1):
        cur_x = x_min + i * dx
        try:
            cur_y = f(cur_x)
        except Exception:
            prev_x, prev_y = cur_x, float("nan")
            continue
        if not math.isnan(prev_y) and not math.isnan(cur_y):
            if abs(cur_y) < 1e-9:
                if not any(abs(cur_x - r) < 1e-4 for r in roots):
                    roots.append(cur_x)
            elif prev_y * cur_y < 0:
                lo, hi = prev_x, cur_x
                flo = prev_y
                for _ in range(50):
                    mid = 0.5 * (lo + hi)
                    fmid = f(mid)
                    if abs(fmid) < 1e-12:
                        lo = hi = mid
                        break
                    if flo * fmid <= 0:
                        hi = mid
                    else:
                        lo = mid
                        flo = fmid
                r = 0.5 * (lo + hi)
                if not any(abs(r - existing) < 1e-4 for existing in roots):
                    roots.append(r)
        prev_x, prev_y = cur_x, cur_y

    return sorted(roots)


def solve_and_plot(expression: str, x_min: float = -5.0, x_max: float = 5.0, points: int = 25) -> dict[str, Any]:
    """Solve an equation or expression step-by-step and return verified plot coordinates."""
    raw = expression.strip()
    if "=" in raw:
        lhs, rhs = raw.split("=", 1)
        expr_str = f"({lhs.strip()}) - ({rhs.strip()})"
        is_equation = True
    else:
        expr_str = raw
        is_equation = False

    norm = _normalize_expr(expr_str)
    try:
        tree = ast.parse(norm, mode="eval")
    except SyntaxError as exc:
        return {"error": f"Invalid math syntax: {exc}"}

    steps: list[dict[str, str]] = []
    roots: list[float] = []
    poly = _extract_poly_coeffs(tree)

    if poly is not None:
        c0, c1, c2, c3 = poly
        steps.append({"title": "Standard Form", "details": f"f(x) = {_fmt_num(c3)}x^3 + {_fmt_num(c2)}x^2 + {_fmt_num(c1)}x + {_fmt_num(c0)}"})
        if abs(c3) > 1e-9:
            # Cubic
            if abs(c0) < 1e-9:
                roots.append(0.0)
                steps.append({"title": "Factor Out x", "details": f"x * ({_fmt_num(c3)}x^2 + {_fmt_num(c2)}x + {_fmt_num(c1)}) = 0 => x = 0"})
            # Rational / numeric roots
            num_roots = _find_real_roots_numeric(tree, -50.0, 50.0, steps=1000)
            roots = num_roots
            if roots:
                steps.append({"title": "Factorization / Root Discovery", "details": "Real roots found: " + ", ".join(f"x = {_fmt_num(r)}" for r in roots)})
                factors = " * ".join(f"(x - {_fmt_num(r)})" if r >= 0 else f"(x + {_fmt_num(-r)})" for r in roots)
                if abs(c3 - 1.0) < 1e-6 and len(roots) == 3:
                    steps.append({"title": "Factored Form", "details": f"{factors} = 0"})
            disc_deriv = (2 * c2) ** 2 - 4 * (3 * c3) * c1
            if disc_deriv >= 0:
                x_e1 = (-2 * c2 - math.sqrt(disc_deriv)) / (6 * c3)
                x_e2 = (-2 * c2 + math.sqrt(disc_deriv)) / (6 * c3)
                steps.append(
                    {
                        "title": "Critical Points (f'(x) = 0)",
                        "details": f"f'(x) = {_fmt_num(3*c3)}x^2 + {_fmt_num(2*c2)}x + {_fmt_num(c1)} = 0 -> x ≈ {_fmt_num(x_e1)}, {_fmt_num(x_e2)}",
                    }
                )
        elif abs(c2) > 1e-9:
            disc = c1 * c1 - 4 * c2 * c0
            steps.append({"title": "Quadratic Discriminant", "details": f"Δ = b^2 - 4ac = {_fmt_num(disc)}"})
            if disc >= 0:
                r1 = (-c1 - math.sqrt(disc)) / (2 * c2)
                r2 = (-c1 + math.sqrt(disc)) / (2 * c2)
                roots = sorted({round(r1, 8), round(r2, 8)})
                steps.append({"title": "Quadratic Formula", "details": "Roots: " + ", ".join(f"x = {_fmt_num(r)}" for r in roots)})
            else:
                steps.append({"title": "Complex Roots", "details": "Δ < 0, no real roots"})
        elif abs(c1) > 1e-9:
            r = -c0 / c1
            roots = [r]
            steps.append({"title": "Linear Solve", "details": f"x = -({_fmt_num(c0)}) / ({_fmt_num(c1)}) = {_fmt_num(r)}"})
    else:
        if "x" not in norm:
            val = _eval_ast(tree, 0.0)
            return {
                "expression": raw,
                "result": _fmt_num(val),
                "steps": [{"title": "Evaluate Expression", "details": f"{raw} = {_fmt_num(val)}"}],
                "roots": [],
                "plot": {"labels": [], "values": []},
            }
        roots = _find_real_roots_numeric(tree, x_min, x_max)
        steps.append({"title": "Numeric Evaluation", "details": f"Scanned [{x_min}, {x_max}] and found roots: {', '.join(_fmt_num(r) for r in roots) or 'none in range'}"})

    if roots and is_equation:
        # Center plot around roots if default bounds used
        rmin, rmax = min(roots), max(roots)
        if x_min == -5.0 and x_max == 5.0:
            span = max(2.0, (rmax - rmin) * 0.6)
            x_min = math.floor(rmin - span)
            x_max = math.ceil(rmax + span)

    n_pts = max(7, min(61, int(points or 25)))
    labels: list[str] = []
    values: list[float] = []
    for i in range(n_pts):
        xv = x_min + (x_max - x_min) * (i / max(1, n_pts - 1))
        try:
            yv = round(_eval_ast(tree, xv), 4)
        except Exception:
            yv = 0.0
        labels.append(_fmt_num(xv))
        values.append(yv)

    return {
        "expression": raw,
        "is_equation": is_equation,
        "roots": [float(_fmt_num(r)) for r in roots],
        "steps": steps,
        "plot": {"labels": labels, "values": values, "x_min": x_min, "x_max": x_max},
    }
