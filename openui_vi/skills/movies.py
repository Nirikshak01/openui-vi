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

    def summarize(self, data: dict[str, Any]) -> str:
        if not data.get("items"):
            return "Could not fetch movies/TV shows."
        return f"Here are the top movies & TV shows from {data.get('source', 'TVMaze')}."

    def render(self, data: dict[str, Any]) -> str:
        items = data.get("items") or []
        if not items:
            err = data.get("error") or "No movies/shows found."
            return f'root = Card([Callout("error", "Movies/TV Fetch Failed", {json.dumps(str(err))})])'

        return f"""root = Card([hdr, kpis, tbl_div, tbl, cards_div, cards_grid, chart_div, chart])
hdr = CardHeader("Movies & TV Explorer ({data.get('source', 'live')})", "Live ratings, genres & posters")
shows = {json.dumps(items)}
kpis = Grid([Metric("Titles", "" + @Count(shows), "Live", "up"), Metric("Avg Rating", "" + @Round(@Avg(shows.score), 2), "/ 10", "up"), Metric("Top Rating", "" + @Max(shows.score), "Peak", "up")], 3)
tbl_div = Divider("Ratings Table")
tbl = Table([Col("Title", shows.title), Col("Rating", shows.score), Col("Genres", shows.genres), Col("Status", shows.status)])
cards_div = Divider("Poster Cards")
cards_grid = Grid(@Each(shows, "m", ImageCard(m.poster, m.title, "movies details · ★" + m.score, Tag(m.genres, null, "sm", "info"), @DrillDown(m.title, "movies", m.id, "api.tvmaze.com"))), 2)
chart_div = Divider("Rating Breakdown")
chart = HorizontalBarChart(shows.title, [Series("Rating", shows.score)])"""

    async def detail(
        self,
        item_id: str,
        title: str = "",
        source: str = "",
        trace: SkillTrace | None = None,
    ) -> dict[str, Any]:
        if not str(item_id).isdigit():
            return {"id": item_id, "title": title or item_id, "source": source or "api.tvmaze.com"}
        cache_key = f"movies:detail:{item_id}"
        cached = GLOBAL_CACHE.get(cache_key)
        if cached is not None:
            return cached
        if trace:
            trace(f"Fetching TVMaze show {item_id}...")
        try:
            s = await http_get_json(f"https://api.tvmaze.com/shows/{item_id}", timeout=10.0, retries=1)
            img = (s.get("image") or {}).get("original") or (s.get("image") or {}).get("medium") or ""
            summary = re.sub(r"<[^>]+>", "", html.unescape(s.get("summary") or "")).strip()[:1200]
            data = {
                "id": str(s.get("id") or item_id),
                "source": "api.tvmaze.com",
                "title": str(s.get("name") or title or "Show"),
                "score": float((s.get("rating") or {}).get("average") or 0),
                "genres": s.get("genres") or ["Drama"],
                "status": str(s.get("status") or ""),
                "premiered": str(s.get("premiered") or ""),
                "poster_url": img,
                "url": str(s.get("url") or ""),
                "summary": summary,
            }
            GLOBAL_CACHE.set(cache_key, data, ttl=300.0)
            return data
        except Exception as exc:
            return {"error": str(exc)}

    def render_detail(self, data: dict[str, Any]) -> str:
        if data.get("error"):
            return f'root = Card([Callout("error", "Show Detail Failed", {json.dumps(str(data["error"]))}), Button("Back", @ToAssistant("back"), "secondary")])'
        title = str(data.get("title") or "Show Details")
        sub = f"{data.get('status', '')} · Premiered {data.get('premiered', '')}".strip(" ·")
        poster = str(data.get("poster_url") or "")
        img_stmt = f"poster = Image({json.dumps(poster)}, {json.dumps(title)})" if poster else 'poster = TextContent("No poster", "small")'
        genres = [str(g) for g in (data.get("genres") or ["Drama"])[:5]]
        summary = str(data.get("summary") or "No summary available.")
        url = str(data.get("url") or "")
        open_btn = f', Button("Open Page", @OpenUrl({json.dumps(url)}), "primary")' if url else ""
        return f"""root = Card([hdr, poster, kpis, tags, div, syn, acts])
hdr = CardHeader({json.dumps(title)}, {json.dumps(sub or "TVMaze")})
{img_stmt}
kpis = Grid([Metric("Rating", {json.dumps(str(data.get("score") or "?"))}, "/ 10", "up"), Metric("Status", {json.dumps(str(data.get("status") or "?"))}, "TVMaze", "neutral")], 2)
tags = Tags({json.dumps(genres)})
div = Divider("Summary")
syn = MarkDownRenderer({json.dumps(summary)})
acts = Buttons([Button("Back", @ToAssistant("back"), "secondary"){open_btn}], "row")"""
