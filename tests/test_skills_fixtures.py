"""End-to-end tests for all 6 data skills using recorded fixtures (no live network)."""

from __future__ import annotations

import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from openui_vi.lang import evaluate_program, parse_program
from openui_vi.skills import get_registry
from openui_vi.skills.ttl_cache import GLOBAL_CACHE
from openui_vi.tui.ansi import strip_ansi
from openui_vi.tui.components import render_document
from openui_vi.tui.image import ImageManager, make_demo_poster


class SkillsRecordedFixtureTests(unittest.TestCase):
    def setUp(self) -> None:
        GLOBAL_CACHE._store.clear()

    def _render_prog(self, prog: str) -> str:
        ev = evaluate_program(parse_program(prog))
        self.assertEqual(ev.errors, [])
        self.assertIsNotNone(ev.root)
        mgr = ImageManager(protocol="halfblock")
        mgr.register_local_image("demo://poster1", make_demo_poster("POSTER", (20, 30, 50), (147, 197, 253)))
        blk, _ = render_document(ev, width=96, form_state={}, page_fields={}, validation_errors={}, image_manager=mgr)
        return "\n".join(strip_ansi(l) for l in blk.lines)

    def test_anime_skill_latest_this_month_fixture_and_offline(self) -> None:
        skill = get_registry().get("anime")
        fixture = {
            "source": "api.jikan.moe",
            "items": [
                {
                    "id": "52991",
                    "title": "Frieren",
                    "score": 9.3,
                    "episodes": 28,
                    "genres": ["Adventure", "Fantasy"],
                    "poster_url": "demo://poster1",
                },
                {
                    "id": "5114",
                    "title": "Solo Leveling",
                    "score": 8.6,
                    "episodes": 12,
                    "genres": ["Action", "Fantasy"],
                    "poster_url": "demo://poster1",
                },
            ],
        }
        with patch("openui_vi.skills.anime.fetch_top_anime", new=AsyncMock(return_value=fixture)) as mock_fetch:
            data = asyncio.run(skill.fetch("latest anime this month"))
            self.assertEqual(mock_fetch.call_count, 1)
            # Second call should hit TTLCache
            data2 = asyncio.run(skill.fetch("latest anime this month"))
            self.assertEqual(mock_fetch.call_count, 1)
            self.assertEqual(data, data2)

        rendered = self._render_prog(skill.render(data))
        self.assertIn("Frieren", rendered)
        self.assertIn("Adventure", rendered)
        self.assertIn("anime details", rendered)

        err_rendered = self._render_prog(skill.render({"items": [], "error": "Request timed out"}))
        self.assertIn("Anime Fetch Failed", err_rendered)
        self.assertIn("Request timed out", err_rendered)

    def test_movies_skill_tvmaze_fixture_and_offline(self) -> None:
        skill = get_registry().get("movies")
        tvmaze_fixture = [
            {
                "id": 1,
                "name": "Severance",
                "rating": {"average": 8.7},
                "genres": ["Drama", "Sci-Fi"],
                "status": "Running",
                "premiered": "2022-02-18",
                "image": {"medium": "demo://poster1"},
                "summary": "<p>Mark leads a team.</p>",
            }
        ]
        with patch("openui_vi.skills.movies.http_get_json", new=AsyncMock(return_value=tvmaze_fixture)):
            data = asyncio.run(skill.fetch("popular movies"))
        rendered = self._render_prog(skill.render(data))
        self.assertIn("Severance", rendered)
        self.assertIn("movies details", rendered)

        with patch("openui_vi.skills.movies.http_get_json", new=AsyncMock(side_effect=TimeoutError("TVMaze timeout"))):
            GLOBAL_CACHE._store.clear()
            err_data = asyncio.run(skill.fetch("popular movies"))
        err_rendered = self._render_prog(skill.render(err_data))
        self.assertIn("Movies/TV Fetch Failed", err_rendered)

    def test_crypto_skill_coingecko_fixture_and_offline(self) -> None:
        skill = get_registry().get("crypto")
        markets_fx = [
            {
                "symbol": "btc",
                "name": "Bitcoin",
                "current_price": 98500.0,
                "price_change_percentage_24h": 3.2,
                "market_cap": 1950000000000,
                "sparkline_in_7d": {"price": [94000, 96000, 98500]},
            }
        ]
        ohlc_fx = [[1700000000000, 94000, 99000, 93500, 98500]]
        with patch("openui_vi.skills.crypto.http_get_json", new=AsyncMock(side_effect=[markets_fx, ohlc_fx])):
            data = asyncio.run(skill.fetch("bitcoin price and candlestick"))
        rendered = self._render_prog(skill.render(data))
        self.assertIn("Bitcoin", rendered)
        self.assertIn("98500", rendered)

        with patch("openui_vi.skills.crypto.http_get_json", new=AsyncMock(side_effect=RuntimeError("Offline"))):
            GLOBAL_CACHE._store.clear()
            err_data = asyncio.run(skill.fetch("bitcoin price"))
        self.assertIn("Market Fetch Failed", self._render_prog(skill.render(err_data)))

    def test_github_skill_fixture_and_offline(self) -> None:
        skill = get_registry().get("github")
        gh_fx = {
            "items": [
                {
                    "full_name": "thesysdev/openui",
                    "stargazers_count": 14500,
                    "forks_count": 1100,
                    "language": "TypeScript",
                    "description": "The OpenUI Lang runtime",
                    "html_url": "https://github.com/thesysdev/openui",
                }
            ]
        }
        with patch("openui_vi.skills.github.http_get_json", new=AsyncMock(return_value=gh_fx)):
            data = asyncio.run(skill.fetch("trending github repos"))
        rendered = self._render_prog(skill.render(data))
        self.assertIn("thesysdev/openui", rendered)

        with patch("openui_vi.skills.github.http_get_json", new=AsyncMock(side_effect=TimeoutError("API timeout"))), patch(
            "openui_vi.skills.github.http_get_text", new=AsyncMock(side_effect=TimeoutError("HTML timeout"))
        ):
            GLOBAL_CACHE._store.clear()
            err_data = asyncio.run(skill.fetch("trending github repos"))
        self.assertIn("GitHub Fetch Failed", self._render_prog(skill.render(err_data)))

    def test_system_skill_proc_and_cache(self) -> None:
        skill = get_registry().get("system")
        data = asyncio.run(skill.fetch("system metrics"))
        rendered = self._render_prog(skill.render(data))
        self.assertIn("System Control Center (/proc)", rendered)
        self.assertIn("CPU Load", rendered)

    def test_web_skill_fixture_and_offline(self) -> None:
        skill = get_registry().get("web")
        web_fx = {
            "url": "https://example.com",
            "title": "Example Domain",
            "text": "# Example\nThis domain is for use in illustrative examples.",
            "images": ["demo://poster1"],
        }
        with patch("openui_vi.skills.web.fetch_webpage", new=AsyncMock(return_value=web_fx)):
            data = asyncio.run(skill.fetch(":open https://example.com"))
        rendered = self._render_prog(skill.render(data))
        self.assertIn("Example Domain", rendered)

        err_rendered = self._render_prog(skill.render({"error": "DNS lookup failed"}))
        self.assertIn("Web Fetch Failed", err_rendered)


if __name__ == "__main__":
    unittest.main()
