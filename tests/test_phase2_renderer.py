"""Phase 2 Renderer Score tests: official component/language coverage & real token streaming."""

from __future__ import annotations

import asyncio
import io
import unittest
from unittest.mock import patch

from openui_vi.config import AppConfig
from openui_vi.gateway import stream_gateway_with_tools
from openui_vi.lang import StreamingParser, evaluate_program, merge_statements, parse_program
from openui_vi.tui.ansi import strip_ansi
from openui_vi.tui.components import render_document
from openui_vi.tui.terminal import TerminalScreen


class Phase2RendererTests(unittest.TestCase):
    def test_official_components_coverage_and_new_gaps_fixed(self) -> None:
        prog = """
root = Card([hdr, txt, md, imd, tb, cal, skel, dml, cit, tc, tr, tg, ig, bar, mbar, mline, marea, seg, fun, f])
hdr = CardHeader("Phase 2 Coverage", "All components")
txt = TextContent("Hello", "large")
md = MarkDownRenderer("**bold** and `code`")
imd = InlineMarkdownRenderer("inline *md*")
tb = TextBlock("text block")
cal = Calendar(2026, 12, 13)
skel = Skeleton("Fetching...")
dml = DotMatrixLoader("Working")
cit = Citation("OpenUI Spec", "https://openui.com")
tc = ToolCall("run_skill", "running")
tr = ToolResult("run_skill", "ok")
tg = ToggleGroup("mode", [ToggleItem("fast", "Fast"), ToggleItem("deep", "Deep")])
ig = IconTag("Verified", "check", "sm", "success")
bar = BarChart(["A", "B"], [Series("S", [10, 20])])
mbar = MiniBarChart(["A", "B"], [Series("S", [5, 15])])
mline = MiniLineChart(["1", "2", "3"], [Series("S", [1, 4, 2])])
marea = MiniAreaChart(["1", "2", "3"], [Series("S", [2, 5, 3])])
seg = SegmentedBar(["Done", "Todo"], [70, 30])
fun = FunnelChart(["Visit", "Signup", "Paid"], [100, 40, 12])
f = Flow([["A", "B", "go"]], [["A", "Start"], ["B", "End"]])
"""
        ev = evaluate_program(parse_program(prog))
        blk, _ = render_document(ev, 90, {}, {}, {}, {})
        plain = "\n".join(strip_ansi(l) for l in blk.lines)
        for expected in ("Phase 2 Coverage", "December 2026", "Fetching...", "OpenUI Spec", "run_skill", "Verified", "Visit", "Start"):
            self.assertIn(expected, plain)

    def test_language_features_builtins_reactive_and_merge(self) -> None:
        prog = """
$x = 10
root = Card([m1, m2, m3, b])
arr = [{"n": "a", "v": 10}, {"n": "b", "v": 20}, {"n": "c", "v": 30}]
m1 = Metric("Count", "" + @Count(arr), "" + @Sum(arr.v), $x > 5 ? "up" : "down")
m2 = Metric("Avg", "" + @Round(@Avg(arr.v), 1), "" + @Max(arr.v), "up")
m3 = TextContent("" + @Count(@Filter(arr, "v", ">", 10)))
b = Button("Reset", Action([@Set($x, 20), @Reset($x)]), "primary")
"""
        ev = evaluate_program(parse_program(prog))
        blk, _ = render_document(ev, 80, {}, {}, {}, {})
        plain = "\n".join(strip_ansi(l) for l in blk.lines)
        self.assertIn("3", plain)
        self.assertIn("20", plain)

        merged = merge_statements(prog, 'm3 = TextContent("patched")')
        self.assertIn('m3 = TextContent("patched")', merged)

    def test_token_streaming_partial_lines_and_forward_refs(self) -> None:
        parser = StreamingParser()
        chunks = [
            "ro",
            "ot = Card([hd",
            "r, tb",
            "l])\nhd",
            'r = CardHeader("Stream", "Live")\n',
            'tb',
            'l = Table([Col("K", ["a"]), Col("V", ["1"])])\n',
        ]
        for ch in chunks[:-1]:
            res = parser.push(ch, is_final=False)
            self.assertIsNotNone(res.statements)
        final_res = parser.push(chunks[-1], is_final=True)
        self.assertIn("root", final_res.statements)
        ev = evaluate_program(final_res, is_final=True)
        blk, _ = render_document(ev, 80, {}, {}, {}, {})
        plain = "\n".join(strip_ansi(l) for l in blk.lines)
        self.assertIn("Stream", plain)
        self.assertIn("a", plain)

    def test_no_flicker_sync_output_and_line_diff(self) -> None:
        screen = TerminalScreen()
        screen.cols, screen.rows = 40, 5
        buf = io.StringIO()
        frame = ["line0", "line1", "line2", "line3", "line4"]
        with patch("sys.stdout", buf), patch.object(screen, "get_size", return_value=(40, 5)):
            screen.render_frame(frame)
            first_out = buf.getvalue()
            self.assertIn("\x1b[?2026h", first_out)
            self.assertIn("\x1b[?2026l", first_out)
            self.assertIn("line2", first_out)

            buf.seek(0)
            buf.truncate(0)
            # Only line2 changes -> unchanged lines must NOT be re-emitted
            frame2 = ["line0", "line1", "CHANGED", "line3", "line4"]
            screen.render_frame(frame2)
            second_out = buf.getvalue()
            self.assertIn("CHANGED", second_out)
            self.assertNotIn("line0", second_out)
            self.assertNotIn("line1", second_out)
            self.assertNotIn("line3", second_out)

    def test_gateway_midstream_error_timeout_and_cancel(self) -> None:
        cfg = AppConfig(api_key="sk-test", base_url="https://api.thesys.dev/v1")

        # 1) Mid-stream SSE error event
        class _FakeStdout:
            def __init__(self, lines: list[bytes]) -> None:
                self._lines = iter(lines)

            async def readline(self) -> bytes:
                return next(self._lines, b"")

        class _FakeProc:
            def __init__(self, lines: list[bytes], rc: int = 0, stderr_txt: bytes = b"") -> None:
                self.stdout = _FakeStdout(lines)
                self.stderr = self
                self._stderr_txt = stderr_txt
                self.returncode = rc

            async def read(self) -> bytes:
                return self._stderr_txt

            async def wait(self) -> int:
                return self.returncode

            def terminate(self) -> None:
                pass

        sse_lines = [
            b'data: {"choices":[{"delta":{"content":"root = Card([t])\\n"}}]}\n',
            b'data: {"error":{"type":"rate_limit","message":"Slow down"}}\n',
        ]

        async def _run_midstream_err() -> list[str]:
            errs: list[str] = []
            deltas: list[str] = []
            with patch("asyncio.create_subprocess_exec", return_value=_FakeProc(sse_lines)):
                await stream_gateway_with_tools(
                    cfg,
                    [{"role": "user", "content": "hi"}],
                    on_delta=deltas.append,
                    on_status=lambda _s: None,
                    on_done=lambda _s: None,
                    on_error=errs.append,
                )
            self.assertEqual(len(deltas), 1)
            return errs

        errs = asyncio.run(_run_midstream_err())
        self.assertTrue(errs and "rate_limit" in errs[0])

        # 2) Curl timeout (exit 28)
        async def _run_timeout() -> list[str]:
            errs_t: list[str] = []
            with patch(
                "asyncio.create_subprocess_exec",
                return_value=_FakeProc([], rc=28, stderr_txt=b"Operation timed out"),
            ):
                await stream_gateway_with_tools(
                    cfg,
                    [{"role": "user", "content": "hi"}],
                    on_delta=lambda _d: None,
                    on_status=lambda _s: None,
                    on_done=lambda _s: None,
                    on_error=errs_t.append,
                )
            return errs_t

        errs_t = asyncio.run(_run_timeout())
        self.assertTrue(errs_t and "timed out" in errs_t[0].lower())

        # 3) Cancel mid-stream cleanly
        async def _run_cancel() -> None:
            class _SlowStdout:
                async def readline(self) -> bytes:
                    await asyncio.sleep(5)
                    return b""

            slow_proc = _FakeProc([])
            slow_proc.stdout = _SlowStdout()  # type: ignore[assignment]
            with patch("asyncio.create_subprocess_exec", return_value=slow_proc):
                task = asyncio.create_task(
                    stream_gateway_with_tools(
                        cfg,
                        [{"role": "user", "content": "hi"}],
                        on_delta=lambda _d: None,
                        on_status=lambda _s: None,
                        on_done=lambda _s: None,
                        on_error=lambda _e: None,
                    )
                )
                await asyncio.sleep(0.02)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task

        asyncio.run(_run_cancel())


if __name__ == "__main__":
    unittest.main()
