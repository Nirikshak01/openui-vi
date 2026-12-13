"""Anime skill: Jikan (MyAnimeList) + AniList GraphQL with poster rendering."""

from __future__ import annotations

import json
import re
from typing import Any

from ..tools.scraper import fetch_top_anime, get_anime_details
from .base import Skill, SkillTrace
from .ttl_cache import GLOBAL_CACHE


class AnimeSkill(Skill):
    name = "anime"
    description = "Latest & popular anime with posters, scores, genres, and drill-down synopsis"
    triggers = ("anime", "manga", "jikan", "anilist", "myanimelist", "otaku", "crunchyroll")

    async def fetch(self, query: str, trace: SkillTrace | None = None) -> dict[str, Any]:
        clean_q = re.sub(
            r"\b(give me|find|show|top|latest|popular|best|new|for me|anime|a|an|the|update|updates|in|this|month|week|season|today|currently|airing)\b",
            "",
            query,
            flags=re.I,
        ).strip()
        filter_kind = "airing" if any(w in query.lower() for w in ("latest", "airing", "month", "week", "new")) else "bypopularity"
        cache_key = f"anime:{filter_kind}:{clean_q}"
        cached = GLOBAL_CACHE.get(cache_key)
        if cached is not None:
            if trace:
                trace("Cache hit -> loaded anime catalog")
            return cached

        if trace:
            trace("scraping anilist/jikan")
        data = await fetch_top_anime(filter_kind=filter_kind, limit=6, query=clean_q or None)
        if trace:
            trace(f"Fetched {len(data.get('items', []))} anime records from {data.get('source', 'API')}")
        if data.get("items"):
            GLOBAL_CACHE.set(cache_key, data, ttl=180.0)
        return data

    def summarize(self, data: dict[str, Any]) -> str:
        if not data.get("items"):
            return "Could not fetch anime updates."
        return f"here is this week's top latest anime update list ({data.get('source', 'live')})."

    def render(self, data: dict[str, Any]) -> str:
        items = data.get("items") or []
        if not items:
            err = data.get("error") or "No anime data returned (offline or API timeout)."
            return f'root = Card([Callout("error", "Anime Fetch Failed", {json.dumps(str(err))})])'

        cards_data = [
            {
                "id": str(it.get("id") or idx),
                "source": str(data.get("source") or ""),
                "title": str(it.get("title") or "Unknown"),
                "score": it.get("score") or 0,
                "eps": str(it.get("episodes") or "?"),
                "genres": [str(g) for g in (it.get("genres") or ["Anime"])[:3]],
                "genre": ", ".join((it.get("genres") or ["Anime"])[:2]),
                "poster": str(it.get("poster_url") or ""),
                "url": str(it.get("url") or ""),
            }
            for idx, it in enumerate(items)
        ]
        return f"""root = Card([hdr, kpis, tbl_div, tbl, cards_div, cards_grid, chart_div, chart])
hdr = CardHeader("Anime Explorer ({data.get('source', 'live')})", "Live posters, scores & genres · Press <CR> on a card for details")
items = {json.dumps(cards_data)}
kpis = Grid([Metric("Results", "" + @Count(items), "Live", "up"), Metric("Avg Score", "" + @Round(@Avg(items.score), 2), "MAL", "up"), Metric("Peak Score", "" + @Max(items.score), "Top", "up")], 3)
tbl_div = Divider("Latest Anime Table")
tbl = Table([Col("Title", items.title), Col("Score", items.score), Col("Eps", items.eps), Col("Genres", @Each(items, "g", List(g.genres, "bullet")))])
cards_div = Divider("Anime Poster Cards")
cards_grid = Grid(@Each(items, "a", ImageCard(a.poster, a.title, "anime details · ★" + a.score, Tag(a.genre, null, "sm", "info"), @DrillDown(a.title, "anime", a.id, a.source))), 2)
chart_div = Divider("Score Comparison")
chart = BarChart(items.title, [Series("Score", items.score)])"""

    async def detail(
        self,
        item_id: str,
        title: str = "",
        source: str = "",
        trace: SkillTrace | None = None,
    ) -> dict[str, Any]:
        cache_key = f"anime:detail:{source}:{item_id or title}"
        cached = GLOBAL_CACHE.get(cache_key)
        if cached is not None:
            if trace:
                trace(f"Cache hit -> {title or item_id}")
            return cached
        if trace:
            trace(f"Fetching anime details ({source or 'jikan'})...")
        target = item_id if str(item_id).isdigit() else (title or item_id)
        data = await get_anime_details(target, source=source)
        if data and not data.get("error"):
            GLOBAL_CACHE.set(cache_key, data, ttl=300.0)
        return data

    def render_detail(self, data: dict[str, Any]) -> str:
        if data.get("error"):
            return f'root = Card([Callout("error", "Anime Detail Failed", {json.dumps(str(data["error"]))}), Button("Back", @ToAssistant("back"), "secondary")])'
        title = str(data.get("title") or "Anime Details")
        jp = str(data.get("title_jp") or "")
        sub = f"{jp} · {data.get('status', '')} · {data.get('aired', '')}".strip(" ·")
        poster = str(data.get("poster_url") or "")
        score = str(data.get("score") or "?")
        eps = str(data.get("episodes") or "?")
        studios = ", ".join(data.get("studios") or []) or "Unknown"
        genres = [str(g) for g in (data.get("genres") or ["Anime"])[:5]]
        synopsis = str(data.get("synopsis") or "No synopsis available.")
        url = str(data.get("url") or "")
        img_stmt = f"poster = Image({json.dumps(poster)}, {json.dumps(title)})" if poster else 'poster = TextContent("No poster", "small")'
        open_btn = f', Button("Open Page", @OpenUrl({json.dumps(url)}), "primary")' if url else ""
        return f"""root = Card([hdr, poster, kpis, tags, div, syn, acts])
hdr = CardHeader({json.dumps(title)}, {json.dumps(sub or "Anime Details")})
{img_stmt}
kpis = Grid([Metric("Score", {json.dumps(score)}, "Rating", "up"), Metric("Episodes", {json.dumps(eps)}, {json.dumps(str(data.get("duration") or ""))}, "neutral"), Metric("Studio", {json.dumps(studios[:24])}, "Main", "neutral")], 3)
tags = Tags({json.dumps(genres)})
div = Divider("Synopsis")
syn = MarkDownRenderer({json.dumps(synopsis)})
acts = Buttons([Button("Back", @ToAssistant("back"), "secondary"){open_btn}], "row")"""
