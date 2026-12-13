"""Phase 1 Core failing tests (TDD): drill-down routing, LLM+skills merge, history, auth, AniList airing."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from openui_vi.config import AppConfig, resolve_api_key_with_source, save_user_config
from openui_vi.lang.evaluator import ActionStep, ActionValue
from openui_vi.skills import get_registry
from openui_vi.tools import router as tool_router
from openui_vi.tools import scraper
from openui_vi.tui.app import OpenUIViApp
from openui_vi.tui.components import Focusable


class Phase1CoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._old_cfg = os.environ.get("OPENUI_VI_CONFIG")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["OPENUI_VI_CONFIG"] = str(Path(self._tmp.name) / "config.json")

    def tearDown(self) -> None:
        if self._old_cfg is None:
            os.environ.pop("OPENUI_VI_CONFIG", None)
        else:
            os.environ["OPENUI_VI_CONFIG"] = self._old_cfg
        self._tmp.cleanup()

    def test_drilldown_routes_to_skill_detail_without_llm_call(self) -> None:
        cfg = AppConfig(api_key=None)
        app = OpenUIViApp(config=cfg, demo_mode=None)
        app.last_tool_data = {"source": "anilist.co"}

        anime_skill = get_registry().get("anime")
        self.assertIsNotNone(anime_skill)
        self.assertTrue(hasattr(anime_skill, "detail"), "Skill must expose detail()")

        foc = Focusable(
            id="f1",
            kind="button",
            label="Open Details",
            doc_row=0,
            doc_col=0,
            width=16,
            action=ActionValue(
                steps=[ActionStep(type="Custom", name="DrillDown", ordered_args=["Attack on Titan", "anime", "16498"])]
            ),
        )

        async def _run() -> None:
            with (
                patch("openui_vi.tui.app.stream_gateway_with_tools") as mock_llm,
                patch.object(
                    anime_skill,
                    "detail",
                    new=AsyncMock(
                        return_value={
                            "id": 16498,
                            "title": "Attack on Titan",
                            "source": "anilist.co",
                            "score": 8.5,
                            "synopsis": "Titans",
                        }
                    ),
                ) as mock_detail,
            ):
                app._execute_action(foc)
                if app._stream_task:
                    await app._stream_task
                mock_llm.assert_not_called()
                mock_detail.assert_awaited_once()
                call_kwargs = mock_detail.call_args.kwargs
                self.assertEqual(str(call_kwargs.get("item_id")), "16498")
                self.assertEqual(call_kwargs.get("source"), "anilist.co")
                self.assertIsNone(app.error_message)

        asyncio.run(_run())

    def test_valid_key_routes_freeform_to_llm_and_merges_skill_tools(self) -> None:
        # 1) Wrong routing fix: "how does the immune system work" must NOT match system skill
        self.assertIsNone(get_registry().match("how does the immune system work"))

        # 2) Unified tools: TOOL_DECLARATIONS exposes skills via execute_tool
        tool_names = {t["function"]["name"] for t in tool_router.TOOL_DECLARATIONS}
        self.assertIn("run_skill", tool_names)

        # 3) With valid key, free-form prompt goes to LLM (not deterministic template)
        cfg = AppConfig(api_key="sk-thesys-valid-test", base_url="https://api.thesys.dev/v1")
        app = OpenUIViApp(config=cfg, demo_mode=None)

        async def _run() -> None:
            with patch("openui_vi.tui.app.stream_gateway_with_tools", new=AsyncMock()) as mock_llm:
                app.launch_prompt("how does the immune system work")
                if app._stream_task:
                    await app._stream_task
                mock_llm.assert_awaited_once()

        asyncio.run(_run())

        # 4) Without key, skill template is clearly labelled as offline/no-key fallback
        cfg_nokey = AppConfig(api_key=None)
        app_nokey = OpenUIViApp(config=cfg_nokey, demo_mode=None)
        with (
            patch.object(cfg_nokey, "get_api_key", return_value=None),
            patch("openui_vi.skills.system.SystemSkill.fetch", new=AsyncMock(return_value={"source": "/proc", "cpu_load": 1.0, "mem_used_gb": 2.0, "mem_total_gb": 8.0, "disk_used_gb": 10.0, "disk_total_gb": 50.0, "procs": []})),
        ):
            async def _run_nokey() -> None:
                app_nokey.launch_prompt("show live system metrics")
                if app_nokey._stream_task:
                    await app_nokey._stream_task
            asyncio.run(_run_nokey())
        self.assertIn("offline", app_nokey.status_text.lower())

    def test_conversation_history_persists_with_skill_data(self) -> None:
        cfg = AppConfig(api_key=None, base_url="https://api.thesys.dev/v1")
        app = OpenUIViApp(config=cfg, demo_mode=None)

        async def _run() -> None:
            with (
                patch.object(cfg, "get_api_key", return_value=None),
                patch(
                    "openui_vi.skills.system.SystemSkill.fetch",
                    new=AsyncMock(return_value={"source": "/proc", "cpu_load": 1.2, "mem_used_gb": 3.0, "mem_total_gb": 8.0, "disk_used_gb": 10.0, "disk_total_gb": 50.0, "procs": []}),
                ),
            ):
                app.launch_prompt("show live system metrics")
                if app._stream_task:
                    await app._stream_task

            # History must now retain user turn + skill data context
            joined = json.dumps(app.messages)
            self.assertIn("show live system metrics", joined)
            self.assertIn("cpu_load", joined)

            # Follow-up non-edit prompt with a valid key must keep prior history, not wipe self.messages
            with (
                patch.object(cfg, "get_api_key", return_value="sk-thesys-valid-test"),
                patch("openui_vi.tui.app.stream_gateway_with_tools", new=AsyncMock()) as mock_llm,
            ):
                app.launch_prompt("explain the memory usage above")
                if app._stream_task:
                    await app._stream_task
                sent_msgs = mock_llm.call_args.args[1]
                self.assertGreaterEqual(len(sent_msgs), 4)
                self.assertIn("cpu_load", json.dumps(sent_msgs))

        asyncio.run(_run())

    def test_auth_saved_key_precedence_and_openai_url_guard(self) -> None:
        save_user_config({"api_key": "sk-saved-setup-key"})
        old_openai = os.environ.get("OPENAI_API_KEY")
        old_thesys = os.environ.get("THESYS_API_KEY")
        os.environ["OPENAI_API_KEY"] = "sk-proj-openai-only"
        os.environ.pop("THESYS_API_KEY", None)
        try:
            # 1) Saved setup key must NOT be overridden by OPENAI_API_KEY
            key, src = resolve_api_key_with_source(base_url="https://api.thesys.dev/v1")
            self.assertEqual(key, "sk-saved-setup-key")
            self.assertIn("saved", src)

            # 2) Never send OPENAI_API_KEY to a non-OpenAI base URL when no saved key / dotenv
            os.remove(os.environ["OPENUI_VI_CONFIG"])
            with patch("openui_vi.config._parse_dotenv_for_key", return_value=None):
                key2, src2 = resolve_api_key_with_source(base_url="https://api.thesys.dev/v1")
                self.assertIsNone(key2)
                self.assertIn("blocked", src2.lower())

                # 3) OPENAI_API_KEY IS allowed for api.openai.com
                key3, src3 = resolve_api_key_with_source(base_url="https://api.openai.com/v1")
                self.assertEqual(key3, "sk-proj-openai-only")
                self.assertIn("OPENAI_API_KEY", src3)
        finally:
            if old_openai is None:
                os.environ.pop("OPENAI_API_KEY", None)
            else:
                os.environ["OPENAI_API_KEY"] = old_openai
            if old_thesys is not None:
                os.environ["THESYS_API_KEY"] = old_thesys

    def test_anilist_airing_fallback_requests_releasing_shows(self) -> None:
        captured: dict[str, object] = {}

        async def fake_post(url: str, body: dict) -> dict:
            captured["body"] = body
            return {
                "data": {
                    "Page": {
                        "media": [
                            {
                                "id": 999,
                                "title": {"english": "Airing Show 2026"},
                                "averageScore": 84,
                                "episodes": 12,
                                "status": "RELEASING",
                                "seasonYear": 2026,
                                "season": "FALL",
                                "genres": ["Action"],
                                "description": "Currently airing",
                                "siteUrl": "https://anilist.co/anime/999",
                                "coverImage": {"large": "https://example.com/p.jpg"},
                            }
                        ]
                    }
                }
            }

        async def _run() -> None:
            with (
                patch("openui_vi.tools.scraper._curl_get_text", side_effect=RuntimeError("jikan timeout")),
                patch("openui_vi.tools.scraper._curl_post_json", side_effect=fake_post),
            ):
                res = await scraper.fetch_top_anime(filter_kind="airing", limit=6)
                self.assertEqual(res["source"], "anilist.co")
                self.assertEqual(res["items"][0]["status"], "RELEASING")
                gql_query = str(captured["body"]["query"])
                self.assertIn("RELEASING", gql_query)

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
