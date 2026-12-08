"""OpenUI Lang 1.0 input validation rules (Sec 5.4)."""

from __future__ import annotations

import math
import re
from typing import Any

_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_URL_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*://[^\s]+$")


def parse_structured_rules(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    return dict(raw)


def _is_empty(value: Any) -> bool:
    if value is None or value == "":
        return True
    if isinstance(value, (list, dict)) and len(value) == 0:
        return True
    return False


def _is_numeric(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return not math.isnan(value)
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return False
        # ECMAScript parseFloat: leading valid float prefix
        m = re.match(r"^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?", s)
        return m is not None
    return False


def _to_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        m = re.match(r"^\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)", value)
        if m:
            try:
                return float(m.group(1))
            except ValueError:
                return None
    return None


def validate_field(value: Any, rules: Any) -> str | None:
    """Validate a single field value against OpenUI Lang 1.0 rules (Sec 5.4)."""
    if not isinstance(rules, dict):
        return None

    empty = _is_empty(value)
    if rules.get("required") and empty:
        return "This field is required"

    if empty:
        return None

    s = str(value)

    if rules.get("email") and not _EMAIL_RE.match(s):
        return "Must be a valid email address"

    if rules.get("url") and not _URL_RE.match(s):
        return "Must be a valid URL"

    if rules.get("numeric") and not _is_numeric(value):
        return "Must be numeric"

    min_len = rules.get("minLength")
    if isinstance(min_len, (int, float)) and len(s) < min_len:
        return f"Minimum length is {int(min_len)}"

    max_len = rules.get("maxLength")
    if isinstance(max_len, (int, float)) and len(s) > max_len:
        return f"Maximum length is {int(max_len)}"

    min_val = rules.get("min")
    if isinstance(min_val, (int, float)):
        num = _to_float(value)
        if num is None or num < float(min_val):
            return f"Minimum value is {min_val}"

    max_val = rules.get("max")
    if isinstance(max_val, (int, float)):
        num = _to_float(value)
        if num is None or num > float(max_val):
            return f"Maximum value is {max_val}"

    pattern = rules.get("pattern")
    if isinstance(pattern, str) and pattern:
        try:
            if not re.search(pattern, s):
                return "Does not match required pattern"
        except re.error:
            pass

    return None
