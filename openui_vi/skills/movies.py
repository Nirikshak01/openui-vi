"""Movies & TV skill: TVMaze public API + HTML fallback with posters and ratings."""

from __future__ import annotations

import html
import json
import re
import urllib.parse
from typing import Any

from .base import Skill, SkillTrace
from .ttl_cache import GLOBAL_CACHE, http_get_json


class MoviesSkill(Skill):
    name = "movies"
    description = "Trending and searched movies/TV shows with posters, ratings, and summaries"
    triggers = ("movie", "movies", "tv show", "tv shows", "tv series", "film", "cinema", "tmdb", "imdb")

    async def fetch(self, query: str, trace: SkillTrace | None = None) -> dict[str, Any]:
        clean_q = re.sub(
            r"\b(give me|find|show|top|latest|popular|trending|best|movies|movie|tv|shows|series|for me)\b",
            "",
            query,
            flags=re.I,
        ).strip()
        cache_key = f"movies:{clean_q or 'trending'}"
        cached = GLOBAL_CACHE.get(cache_key)
        if cached is not None:
            if trace:
                trace("Cache hit -> loaded shows/movies")
            return cached

        if trace:
            trace("Fetching live TVMaze catalog...")
        items: list[dict[str, Any]] = []
        try:
            if clean_q:
                url = f"https://api.tvmaze.com/search/shows?q={urllib.parse.quote(clean_q)}"
                rows = await http_get_json(url, timeout=10.0, retries=1)
                raw_shows = [r.get("show", {}) for r in rows[:6] if isinstance(r, dict)]
            else:
                # Fetch popular schedule/shows index
                rows = await http_get_json("https://api.tvmaze.com/shows?page=0", timeout=10.0, retries=1)
                rows_sorted = sorted(
                    [r for r in rows if isinstance(r, dict) and (r.get("rating") or {}).get("average")],
                    key=lambda r: float((r.get("rating") or {}).get("average") or 0),
                    reverse=True,
                )
                raw_shows = rows_sorted[:6]

            for s in raw_shows:
                img = (s.get("image") or {}).get("medium") or (s.get("image") or {}).get("original") or ""
                summary = re.sub(r"<[^>]+>", "", html.unescape(s.get("summary") or "")).strip()[:280]
                items.append(
                    {
                        "id": str(s.get("id") or ""),
                        "title": str(s.get("name") or "Unknown"),
                        "score": float((s.get("rating") or {}).get("average") or 0),
                        "genres": ", ".join((s.get("genres") or ["Drama"])[:2]),
                        "status": str(s.get("status") or "Unknown"),
                        "premiered": str(s.get("premiered") or ""),
                        "poster": img,
                        "summary": summary,
                    }
                )
            res = {"source": "api.tvmaze.com", "items": items}
            if items:
                GLOBAL_CACHE.set(cache_key, res, ttl=180.0)
            if trace:
                trace(f"Parsed {len(items)} titles with poster URLs")
            return res
        except Exception as exc:
            return {"source": "api.tvmaze.com", "items": [], "error": str(exc)}

    def render(self, data: dict[str, Any]) -> str:
        items = data.get("items") or []
        if not items:
            err = data.get("error") or "No movies/shows found."
            return f'root = Card([Callout("error", "Movies/TV Fetch Failed", {json.dumps(str(err))})])'

        return f"""root = Card([hdr, tabs])
hdr = CardHeader("Movies & TV Explorer ({data.get('source', 'live')})", "Live ratings, genres & posters")
shows = {json.dumps(items)}
tabs = Tabs([t_grid, t_tbl, t_chart])
t_grid = TabItem("grid", "Posters", [kpis, cards])
kpis = Grid([Metric("Titles", "" + @Count(shows), "Live", "up"), Metric("Avg Rating", "" + @Round(@Avg(shows.score), 2), "/ 10", "up"), Metric("Top Rating", "" + @Max(shows.score), "Peak", "up")], 3)
cards = VisualCardBlock(@Each(shows, "m", VisualCardItem(m.id, Image(m.title, m.poster), BoldText(m.title + " (" + m.score + ")"), Tag(m.genres, null, "sm", "info"))), "grid", true)
t_tbl = TabItem("tbl", "Table", [tbl])
tbl = Table([Col("Title", shows.title), Col("Rating", shows.score), Col("Genres", shows.genres), Col("Status", shows.status)])
t_chart = TabItem("chart", "Ratings Chart", [HorizontalBarChart(shows.title, [Series("Rating", shows.score)])])"""
