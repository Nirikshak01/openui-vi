"""Hacker News skill: live top tech stories with scores, domains, and comments."""

from __future__ import annotations

import json
from typing import Any

from ..tools.scraper import fetch_hackernews
from .base import Skill, SkillTrace
from .ttl_cache import GLOBAL_CACHE


class HackerNewsSkill(Skill):
    name = "hackernews"
    description = "Top Hacker News tech stories with points, comments, and domains"
    triggers = ("hackernews", "hacker news", "hn", "tech news", "top stories")

    async def fetch(self, query: str, trace: SkillTrace | None = None) -> dict[str, Any]:
        cached = GLOBAL_CACHE.get("hn:top")
        if cached is not None:
            if trace:
                trace("Cache hit -> Hacker News top stories")
            return cached
        if trace:
            trace("Fetching top stories from hacker-news.firebaseio.com...")
        data = await fetch_hackernews(limit=8)
        if not data.get("error"):
            GLOBAL_CACHE.set("hn:top", data, ttl=90.0)
        if trace:
            trace(f"Loaded {len(data.get('items', []))} HN stories")
        return data

    def render(self, data: dict[str, Any]) -> str:
        if data.get("error"):
            return f'root = Card([Callout("error", "Hacker News Unavailable", {json.dumps(str(data["error"]))})])'
        items = data.get("items") or []
        if not items:
            return 'root = Card([Callout("warning", "No Stories", "No Hacker News stories returned.")])'

        rows_json = json.dumps(
            [
                {
                    "title": it["title"][:60],
                    "domain": it["domain"],
                    "score": f"▲ {it['score']}",
                    "comments": str(it["comments"]),
                }
                for it in items
            ]
        )
        labels = [it["title"][:16] for it in items[:6]]
        scores = [int(it.get("score") or 0) for it in items[:6]]
        top_url = items[0]["url"]

        return f"""root = Card([hdr, tbl, div, chart, actions])
hdr = CardHeader("Hacker News — Top Stories", "Live feed from hacker-news.firebaseio.com")
rows = {rows_json}
tbl = Table([Col("Title", rows.title), Col("Domain", rows.domain), Col("Score", rows.score), Col("Comments", rows.comments)])
div = Divider("Points Distribution")
chart = BarChart({json.dumps(labels)}, [Series("Points", {json.dumps(scores)})])
actions = Buttons([Button("Open Top Story", @OpenUrl({json.dumps(top_url)}), "primary")], "row")"""
