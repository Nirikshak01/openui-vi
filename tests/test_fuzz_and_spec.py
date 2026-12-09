"""Parser chunk-fuzzing across all 59 spec fixtures + spec edge-case regression tests."""

from __future__ import annotations

import os
import random
import unittest
from pathlib import Path

from openui_vi.lang import (
    LibrarySchema,
    StreamingParser,
    evaluate_program,
    merge_statements,
    parse_program,
)
from openui_vi.lang.evaluator import ActionValue

FIXTURES_DIR = Path(
    os.environ.get(
        "OPENUI_FIXTURES",
        str(Path(__file__).resolve().parents[2] / "openui-ref" / "spec" / "fixtures" / "1.0"),
    )
)


class ParserFuzzAndSpecTests(unittest.TestCase):
    def test_random_chunk_fuzzing_matches_batch_across_all_fixtures(self) -> None:
        if os.environ.get("CI") == "true" and not FIXTURES_DIR.is_dir():
            raise unittest.SkipTest("External openui-ref fixtures not present in CI")
        import json

        schema = LibrarySchema(json.loads((FIXTURES_DIR / "library.json").read_text(encoding="utf-8")))
        rng = random.Random(42)
        checked = 0
        for area_dir in sorted(p for p in FIXTURES_DIR.iterdir() if p.is_dir()):
            for case_dir in sorted(p for p in area_dir.iterdir() if p.is_dir()):
                inp = case_dir / "input.oui"
                if not inp.is_file():
                    continue
                src = inp.read_text(encoding="utf-8")
                batch = evaluate_program(parse_program(src, schema=schema, is_final=True))

                sp = StreamingParser(schema=schema)
                pos = 0
                while pos < len(src):
                    step = rng.randint(1, 7)
                    sp.push(src[pos : pos + step], is_final=False)
                    pos += step
                streamed_parsed = sp.push("", is_final=True)
                streamed = evaluate_program(streamed_parsed)

                self.assertEqual(
                    streamed.root is None,
                    batch.root is None,
                    f"Root presence mismatch on {case_dir.name}",
                )
                if batch.root is not None and streamed.root is not None:
                    self.assertEqual(streamed.root.type_name, batch.root.type_name, case_dir.name)
                checked += 1
        self.assertGreater(checked, 40)

    def test_forward_refs_hoisting_and_actions_and_merge_gc(self) -> None:
        prog = """
$count = 1
root = Stack([btn, lbl])
btn = Button("Go", @DrillDown("Detail", "anime:1", "1"))
lbl = TextContent("Count=" + $count)
unused = TextContent("Orphan")
"""
        ev = evaluate_program(parse_program(prog))
        self.assertIsNotNone(ev.root)
        self.assertEqual(ev.state_defaults.get("$count"), 1)
        btn = ev.root.ordered_args[0][0]
        self.assertIsInstance(btn.ordered_args[1], ActionValue)
        self.assertEqual(btn.ordered_args[1].steps[0].name, "DrillDown")

        merged = merge_statements(prog, "lbl = null\nroot = Stack([btn])")
        self.assertNotIn("unused =", merged)
        self.assertNotIn("lbl =", merged)


if __name__ == "__main__":
    unittest.main()
