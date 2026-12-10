"""Tests for auto-discovered skills, natural-language routing, TTL cache, and skill rendering."""

from __future__ import annotations

import unittest

from openui_vi.lang import evaluate_program, parse_program
from openui_vi.skills import get_registry
from openui_vi.skills.ttl_cache import TTLCache


class SkillsSystemTests(unittest.TestCase):
    def test_auto_discovery_finds_all_six_skills(self) -> None:
        reg = get_registry()
        names = {s.name for s in reg.list_skills()}
        self.assertTrue({"anime", "crypto", "git", "github", "hackernews", "movies", "system", "web"}.issubset(names))

    def test_natural_language_routing(self) -> None:
        reg = get_registry()
        self.assertEqual(reg.match("give me latest popular anime").name, "anime")
        self.assertEqual(reg.match("show trending github repos").name, "github")
        self.assertEqual(reg.match("bitcoin price and candlestick chart").name, "crypto")
        self.assertEqual(reg.match("popular tv shows and movies").name, "movies")
        self.assertEqual(reg.match("show live system metrics and top processes control center").name, "system")
        self.assertEqual(reg.match("https://example.com").name, "web")

    def test_ttl_cache_store_and_expire(self) -> None:
        c = TTLCache(default_ttl=10.0)
        c.set("k1", {"ok": True}, ttl=10.0)
        self.assertEqual(c.get("k1"), {"ok": True})
        c.set("k2", {"expired": True}, ttl=-1.0)
        self.assertIsNone(c.get("k2"))

    def test_skills_render_valid_openui_lang(self) -> None:
        reg = get_registry()

        anime_prog = reg.get("anime").render(
            {
                "source": "jikan.moe",
                "items": [{"id": "1", "title": "Frieren", "score": 9.3, "episodes": 28, "genres": ["Adventure"], "poster_url": "demo://frieren"}],
            }
        )
        self.assertIsNotNone(evaluate_program(parse_program(anime_prog)).root)

        crypto_prog = reg.get("crypto").render(
            {
                "source": "api.coingecko.com",
                "coins": [{"symbol": "BTC", "name": "Bitcoin", "price": 98000, "change_24h": 2.5, "mcap_b": 1900, "spark": [95000, 97000, 98000]}],
                "candles": [{"o": 95000, "h": 99000, "l": 94500, "c": 98000}],
            }
        )
        self.assertIsNotNone(evaluate_program(parse_program(crypto_prog)).root)

        gh_prog = reg.get("github").render(
            {
                "source": "api.github.com",
                "repos": [{"name": "thesysdev/openui", "stars": 12000, "forks": 900, "lang": "TypeScript", "desc": "OpenUI", "url": "https://github.com/thesysdev/openui"}],
            }
        )
        self.assertIsNotNone(evaluate_program(parse_program(gh_prog)).root)

        mov_prog = reg.get("movies").render(
            {
                "source": "api.tvmaze.com",
                "items": [{"id": "10", "title": "Severance", "score": 8.7, "genres": "Sci-Fi", "status": "Running", "poster": ""}],
            }
        )
        self.assertIsNotNone(evaluate_program(parse_program(mov_prog)).root)

        web_prog = reg.get("web").render(
            {"url": "https://example.com", "title": "Example Domain", "text": "Hello world", "images": []}
        )
        self.assertIsNotNone(evaluate_program(parse_program(web_prog)).root)

        sys_prog = reg.get("system").render(
            {
                "source": "local:/proc",
                "metrics": {
                    "host": "arch",
                    "kernel": "6.12",
                    "load_str": "0.42",
                    "mem_pct": 48.0,
                    "mem_used": 4096,
                    "mem_total": 8192,
                    "cpu_pct": 14.2,
                    "uptime": "2h",
                    "processes": [{"pid": "1", "user": "root", "cmd": "systemd", "cpu": "0.1%", "mem": "0.2%", "cpu_val": 0.1}],
                },
            }
        )
        self.assertIsNotNone(evaluate_program(parse_program(sys_prog)).root)


if __name__ == "__main__":
    unittest.main()
