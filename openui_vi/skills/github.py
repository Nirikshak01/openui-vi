"""GitHub skill: Trending repositories & repo search via GitHub REST API + HTML scrape fallback."""

from __future__ import annotations

import json
import re
import urllib.parse
from typing import Any

from .base import Skill, SkillTrace
from .ttl_cache import GLOBAL_CACHE, http_get_json, http_get_text


class GitHubSkill(Skill):
    name = "github"
    description = "Trending GitHub repositories, stars, forks, languages, and repo summaries"
    triggers = ("github", "repo", "repos", "trending", "stars", "open source", "opensource")

    async def fetch(self, query: str, trace: SkillTrace | None = None) -> dict[str, Any]:
        clean_q = re.sub(
            r"\b(give me|find|show|top|latest|popular|trending|github|repos|repo|repositories|for me)\b",
            "",
            query,
            flags=re.I,
        ).strip()
        cache_key = f"github:{clean_q or 'trending'}"
        cached = GLOBAL_CACHE.get(cache_key)
        if cached is not None:
            if trace:
                trace("Cache hit -> loaded GitHub repositories")
            return cached

        if trace:
            trace("Querying GitHub Search API...")
        repos: list[dict[str, Any]] = []
        try:
            q_param = clean_q if clean_q else "stars:>5000 pushed:>2026-01-01"
            api_url = f"https://api.github.com/search/repositories?q={urllib.parse.quote(q_param)}&sort=stars&order=desc&per_page=8"
            payload = await http_get_json(
                api_url,
                headers={"Accept": "application/vnd.github+json"},
                timeout=10.0,
                retries=1,
            )
            for r in (payload.get("items") or [])[:8]:
                repos.append(
                    {
                        "name": str(r.get("full_name") or r.get("name") or ""),
                        "stars": int(r.get("stargazers_count") or 0),
                        "forks": int(r.get("forks_count") or 0),
                        "lang": str(r.get("language") or "Other"),
                        "desc": str(r.get("description") or "")[:120],
                        "url": str(r.get("html_url") or ""),
                    }
                )
            res = {"source": "api.github.com", "repos": repos}
            if repos:
                GLOBAL_CACHE.set(cache_key, res, ttl=180.0)
            if trace:
                trace(f"Fetched {len(repos)} repositories from GitHub API")
            return res
        except Exception as exc:
            # Structured HTML scrape fallback on github.com/trending
            try:
                if trace:
                    trace("API fallback -> scraping github.com/trending...")
                html_txt = await http_get_text("https://github.com/trending", timeout=10.0)
                matches = re.findall(r'<h2[^>]*>.*?<a[^>]+href="/([^"/]+/[^"/]+)"', html_txt, re.S)[:8]
                for full_name in matches:
                    repos.append(
                        {
                            "name": full_name.strip(),
                            "stars": 0,
                            "forks": 0,
                            "lang": "Trending",
                            "desc": "GitHub Trending Repository",
                            "url": f"https://github.com/{full_name.strip()}",
                        }
                    )
                res = {"source": "github.com/trending", "repos": repos}
                if repos:
                    GLOBAL_CACHE.set(cache_key, res, ttl=180.0)
                return res
            except Exception as exc2:
                return {"source": "github", "repos": [], "error": f"{exc}; {exc2}"}

    def render(self, data: dict[str, Any]) -> str:
        repos = data.get("repos") or []
        if not repos:
            err = data.get("error") or "No GitHub repositories found."
            return f'root = Card([Callout("error", "GitHub Fetch Failed", {json.dumps(str(err))})])'

        return f"""root = Card([hdr, kpis, tabs])
hdr = CardHeader("GitHub Repositories ({data.get('source', 'live')})", "Stars, forks & language breakdown")
repos = {json.dumps(repos)}
kpis = Grid([Metric("Repositories", "" + @Count(repos), "Live", "up"), Metric("Top Stars", "" + @Max(repos.stars), "Peak", "up"), Metric("Total Forks", "" + @Sum(repos.forks), "Network", "neutral")], 3)
tabs = Tabs([t_tbl, t_chart, t_list])
t_tbl = TabItem("tbl", "Repositories", [Table([Col("Repo", repos.name), Col("Stars", repos.stars), Col("Forks", repos.forks), Col("Lang", @Each(repos, "r", Tag(r.lang, null, "sm", "info")))])])
t_chart = TabItem("chart", "Stars Chart", [HorizontalBarChart(repos.name, [Series("Stars", repos.stars)])])
t_list = TabItem("list", "Descriptions", [ListBlock(@Each(repos, "r", ListItem(r.name, r.desc, null, "Open", @OpenUrl(r.url))), "number")])"""
