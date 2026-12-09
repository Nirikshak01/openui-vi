"""Official OpenUI 1.0 conformance test runner against openui-ref/spec/fixtures/1.0."""

from __future__ import annotations

import json
import os
import re
import unittest
from pathlib import Path
from typing import Any

from openui_vi.lang import (
    LibrarySchema,
    StreamingParser,
    evaluate_program,
    merge_statements,
    parse_program,
    parse_structured_rules,
    serialize_tree,
    validate_field,
)
from openui_vi.lang.evaluator import ActionValue, BindingRef, ElementNode

FIXTURES_DIR = Path(
    os.environ.get(
        "OPENUI_FIXTURES",
        str(Path(__file__).resolve().parents[2] / "openui-ref" / "spec" / "fixtures" / "1.0"),
    )
)


def _summarize_action(val: ActionValue, schema: LibrarySchema) -> dict[str, Any]:
    actions = []
    for st in val.steps:
        if st.type == "ToAssistant":
            args = [st.message] if st.context is None else [st.message, st.context]
            actions.append({"action": "ToAssistant", "args": args})
        elif st.type == "OpenUrl":
            actions.append({"action": "OpenUrl", "args": [st.url]})
        elif st.type == "Set":
            actions.append({"action": "Set", "args": [st.target, st.value]})
        elif st.type == "Reset":
            actions.append({"action": "Reset", "args": st.targets})
        elif st.type == "Run":
            actions.append({"action": "Run", "args": [st.target]})
        else:
            actions.append({"action": st.name, "args": st.ordered_args})
    return {"actions": actions}


def _summarize(v: Any, schema: LibrarySchema) -> Any:
    if v is None:
        return None
    if isinstance(v, BindingRef):
        return {"$binding": v.target}
    if isinstance(v, ActionValue):
        return _summarize_action(v, schema)
    if isinstance(v, ElementNode):
        props: dict[str, Any] = {}
        for k, pv in v.props.items():
            sv = _summarize(pv, schema)
            if sv is not None:
                props[k] = sv
        return {"type": v.type_name, "props": props}
    if isinstance(v, list):
        return [_summarize(x, schema) for x in v]
    if isinstance(v, dict):
        return {k: _summarize(pv, schema) for k, pv in v.items()}
    return v


def _same_json(a: Any, b: Any) -> bool:
    if type(a) is bool or type(b) is bool:
        return type(a) is type(b) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return float(a) == float(b)
    if type(a) is not type(b):
        return False
    if isinstance(a, list):
        return len(a) == len(b) and all(_same_json(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_same_json(a[k], b[k]) for k in a)
    return a == b


def _claims(expected: list[dict[str, Any]], actual: list[dict[str, Any]]) -> bool:
    pool = list(actual)
    for e in sorted(expected, key=lambda x: -len(x)):
        match_idx = None
        for idx, a in enumerate(pool):
            if all(_same_json(v, a.get(k)) for k, v in e.items()):
                match_idx = idx
                break
        if match_idx is None:
            return False
        pool.pop(match_idx)
    return True


def _eval_to_canonical(parsed, schema: LibrarySchema) -> dict[str, Any]:
    res = evaluate_program(
        parsed,
        custom_functions={"Upper": lambda text="": str(text).upper()},
        is_final=True,
    )
    err_objs = [e.to_dict() for e in res.errors]
    errs = [e.to_summary() for e in res.errors]
    return {
        "tree": res.root,
        "root": _summarize(res.root, schema),
        "errors": errs,
        "errorObjects": err_objs,
        "unresolved": res.unresolved,
        "orphans": res.orphans,
        "incomplete": res.incomplete,
        "state": res.state_defaults,
    }


def _check_case(case_id: str, expected: dict[str, Any], parsed, schema: LibrarySchema, statements: list[str] | None = None) -> list[str]:
    actual = _eval_to_canonical(parsed, schema)
    actual["statements"] = statements
    diffs: list[str] = []
    optional = {"state", "statements", "errorObjects"}

    for key in ("root", "errors", "unresolved", "orphans", "incomplete", "state", "statements", "errorObjects"):
        if key not in expected and key in optional:
            continue
        want = expected.get(key)
        got = actual.get(key)
        ok = False
        if key == "errors":
            ok = len(want) == len(got) and _claims(want, got)
        elif key == "errorObjects":
            ok = _claims(want, got)
        elif key in ("unresolved", "orphans"):
            ok = sorted(set(want)) == sorted(set(got))
        else:
            ok = _same_json(want, got)
        if not ok:
            diffs.append(f"{key}: expected {json.dumps(want)}, got {json.dumps(got)}")

    if "-roundtrip-" in case_id and actual["tree"] is not None:
        text = serialize_tree(actual["tree"], schema)
        again = _eval_to_canonical(parse_program(text, schema=schema, is_final=True), schema)["root"]
        if not _same_json(again, expected["root"]):
            diffs.append(f"roundtrip: {text!r} parsed to {json.dumps(again)}")

    return diffs


class OpenUIConformanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if os.environ.get("CI") == "true" and not FIXTURES_DIR.is_dir():
            raise unittest.SkipTest(f"External openui-ref fixtures not present in CI: {FIXTURES_DIR}")
        spec = json.loads((FIXTURES_DIR / "library.json").read_text(encoding="utf-8"))
        cls.schema = LibrarySchema(spec)

    def test_all_spec_fixtures(self) -> None:
        self.assertTrue(FIXTURES_DIR.is_dir(), f"Fixtures dir missing: {FIXTURES_DIR}")
        failures: list[str] = []
        total = 0

        for area_dir in sorted(p for p in FIXTURES_DIR.iterdir() if p.is_dir()):
            for case_dir in sorted(p for p in area_dir.iterdir() if p.is_dir()):
                total += 1
                case_id = f"{area_dir.name}/{case_dir.name}"
                files = {f.name: f.read_text(encoding="utf-8") for f in case_dir.iterdir() if f.is_file()}

                if "validation.json" in files:
                    cases = json.loads(files["validation.json"])["cases"]
                    for i, c in enumerate(cases):
                        err = validate_field(c["value"], parse_structured_rules(c["rules"]))
                        if (err is None) != c["valid"]:
                            failures.append(f"{case_id} case {i}: rules={c['rules']} val={c['value']!r} -> {err!r}")
                    continue

                expected = json.loads(files["expected.json"])
                if "chunks.json" in files:
                    chunks = json.loads(files["chunks.json"])
                    sp = StreamingParser(schema=self.schema)
                    for i, ch in enumerate(chunks):
                        sp.push(ch, is_final=(i == len(chunks) - 1))
                    streamed_res = sp.push("", is_final=True)
                    batch_res = parse_program("".join(chunks), schema=self.schema, is_final=True)
                    for d in _check_case(case_id, expected, streamed_res, self.schema):
                        failures.append(f"{case_id} [streamed]: {d}")
                    for d in _check_case(case_id, expected, batch_res, self.schema):
                        failures.append(f"{case_id} [batch]: {d}")
                    continue

                if "patch.oui" in files:
                    merged = merge_statements(files["input.oui"], files["patch.oui"])
                    stmts = [
                        m.group(1)
                        for l in merged.splitlines()
                        if (m := re.match(r"^(\$?\w+)\s*=(?!=)", l))
                    ]
                    parsed = parse_program(merged, schema=self.schema, is_final=True)
                    for d in _check_case(case_id, expected, parsed, self.schema, statements=stmts):
                        failures.append(f"{case_id}: {d}")
                    continue

                parsed = parse_program(files["input.oui"], schema=self.schema, is_final=True)
                for d in _check_case(case_id, expected, parsed, self.schema):
                    failures.append(f"{case_id}: {d}")

        self.assertGreater(total, 40)
        if failures:
            self.fail(f"{len(failures)} conformance failure(s) across {total} cases:\n  " + "\n  ".join(failures))


if __name__ == "__main__":
    unittest.main()
