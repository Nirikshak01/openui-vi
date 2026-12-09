"""Anime skill: Jikan (MyAnimeList) + AniList GraphQL with poster rendering."""

from __future__ import annotations

import json
import re
from typing import Any

from ..tools.scraper import fetch_top_anime
from .base import Skill, SkillTrace
from .ttl_cache import GLOBAL_CACHE


class AnimeSkill(Skill):
    name = "anime"
    description = "Latest & popular anime with posters, scores, genres, and drill-down synopsis"
    triggers = ("anime", "manga", "jikan", "anilist", "myanimelist", "otaku", "crunchyroll")

    async def fetch(self, query: str, trace: SkillTrace | None = None) -> dict[str, Any]:
        clean_q = re.sub(r"\b(give me|find|show|top|latest|popular|best|new|for me|anime)\b", "", query, flags=re.I).strip()
        filter_kind = "airing" if "latest" in query.lower() or "airing" in query.lower() else "bypopularity"
        cache_key = f"anime:{filter_kind}:{clean_q}"
        cached = GLOBAL_CACHE.get(cache_key)
        if cached is not None:
            if trace:
                trace("Cache hit -> loaded anime catalog")
            return cached

        if trace:
            trace(f"Searching anime API ({filter_kind})...")
        data = await fetch_top_anime(filter_kind=filter_kind, limit=6, query=clean_q or None)
        if trace:
            trace(f"Fetched {len(data.get('items', []))} anime records from {data.get('source', 'API')}")
        if data.get("items"):
            GLOBAL_CACHE.set(cache_key, data, ttl=180.0)
        return data

    def render(self, data: dict[str, Any]) -> str:
        items = data.get("items") or []
        if not items:
            err = data.get("error") or "No anime data returned."
            return f'root = Card([Callout("error", "Anime Fetch Failed", {json.dumps(str(err))})])'

        cards_data = [
            {
                "id": str(it.get("id") or idx),
                "title": str(it.get("title") or "Unknown"),
                "score": it.get("score") or 0,
                "eps": str(it.get("episodes") or "?"),
                "genre": ", ".join((it.get("genres") or ["Anime"])[:2]),
                "poster": str(it.get("poster_url") or ""),
                "url": str(it.get("url") or ""),
            }
            for idx, it in enumerate(items)
        ]
        return f"""root = Card([hdr, tabs])
hdr = CardHeader("Anime Explorer ({data.get('source', 'live')})", "Live posters, scores & genres · Press <CR> to inspect or expand source")
items = {json.dumps(cards_data)}
tabs = Tabs([tab_cards, tab_tbl, tab_chart])
tab_cards = TabItem("posters", "Poster Grid", [kpis, grid])
kpis = Grid([Metric("Results", "" + @Count(items), "Live", "up"), Metric("Avg Score", "" + @Round(@Avg(items.score), 2), "MAL", "up"), Metric("Peak Score", "" + @Max(items.score), "Top", "up")], 3)
grid = VisualCardBlock(@Each(items, "a", VisualCardItem(a.id, Image(a.title, a.poster), BoldText(a.title + " (" + a.score + ")"), Tag(a.genre, null, "sm", "info"))), "grid", true, @ToAssistant("Show full anime details", {{ skill: "anime" }}))
tab_tbl = TabItem("table", "Rankings", [tbl])
tbl = Table([Col("Title", items.title), Col("Score", items.score), Col("Eps", items.eps), Col("Genres", items.genre)])
tab_chart = TabItem("chart", "Scores", [BarChart(items.title, [Series("Score", items.score)])])"""
