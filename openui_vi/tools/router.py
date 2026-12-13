"""Agentic tool router & Gateway OpenAI function-calling declarations."""

from __future__ import annotations

import json
from typing import Any

from ..skills import get_registry
from .math_engine import solve_and_plot
from .scraper import fetch_top_anime, fetch_webpage, get_anime_details
from .system import get_system_metrics

TOOL_DECLARATIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "run_skill",
            "description": "Run a live openui-vi skill plugin (anime, movies, crypto, github, hackernews, web, system, git) to fetch real-time data.",
            "parameters": {
                "type": "object",
                "properties": {
                    "skill": {
                        "type": "string",
                        "description": "Skill name: anime, movies, crypto, github, hackernews, web, system, or git.",
                    },
                    "query": {"type": "string", "description": "Search query, URL, or prompt for the skill."},
                },
                "required": ["skill", "query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_top_anime",
            "description": "Fetch live top/popular/airing anime list or search anime from MyAnimeList/AniList with real poster image URLs, scores, episodes, and synopsis.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filter_kind": {
                        "type": "string",
                        "enum": ["bypopularity", "airing", "upcoming", "favorite"],
                        "description": "Ranking filter when not searching by query.",
                    },
                    "query": {"type": "string", "description": "Optional search term for specific anime."},
                    "limit": {"type": "integer", "description": "Number of anime items (1-12)."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_anime_details",
            "description": "Fetch full metadata, synopsis, studios, genres, trailer URL, and high-res poster for a single anime by MAL ID or title.",
            "parameters": {
                "type": "object",
                "properties": {
                    "anime_id": {"type": "string", "description": "MyAnimeList ID or anime title."},
                },
                "required": ["anime_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_webpage",
            "description": "Fetch a public HTTP/HTTPS webpage and extract title, image URLs, and clean text.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "max_chars": {"type": "integer"},
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "solve_and_plot",
            "description": "Solve a math equation or expression step-by-step and compute verified (x, y) plot points for LineChart/BarChart.",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "Equation or expression in x, e.g. 'x^3 - 6x^2 + 11x - 6 = 0'."},
                    "x_min": {"type": "number"},
                    "x_max": {"type": "number"},
                    "points": {"type": "integer"},
                },
                "required": ["expression"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_system_metrics",
            "description": "Get real-time local CPU load, RAM/disk usage, uptime, and top processes.",
            "parameters": {
                "type": "object",
                "properties": {
                    "top_n": {"type": "integer", "description": "Number of top processes (default 8)."},
                },
            },
        },
    },
]


async def execute_tool(name: str, args: dict[str, Any] | None = None) -> Any:
    """Execute a registered live skill or tool asynchronously and return JSON-serializable output."""
    a = args or {}
    if name == "run_skill":
        sk_name = str(a.get("skill", "")).strip()
        sk = get_registry().get(sk_name)
        if sk is None:
            return {"error": f"Unknown skill: {sk_name}"}
        return await sk.fetch(str(a.get("query", "")))
    if name == "fetch_top_anime":
        return await fetch_top_anime(
            filter_kind=str(a.get("filter_kind", "bypopularity")),
            limit=int(a.get("limit", 6)),
            query=a.get("query"),
        )
    if name == "get_anime_details":
        return await get_anime_details(a.get("anime_id", ""), source=str(a.get("source", "")))
    if name == "fetch_webpage":
        sk = get_registry().get("web")
        if sk is not None:
            return await sk.fetch(str(a.get("url", "")))
        return await fetch_webpage(str(a.get("url", "")), int(a.get("max_chars", 4000)))
    if name == "solve_and_plot":
        return solve_and_plot(
            expression=str(a.get("expression", "0")),
            x_min=float(a.get("x_min", -5.0)),
            x_max=float(a.get("x_max", 5.0)),
            points=int(a.get("points", 25)),
        )
    if name == "get_system_metrics":
        sk = get_registry().get("system")
        if sk is not None:
            return await sk.fetch(f"system metrics top {int(a.get('top_n', 8))}")
        return get_system_metrics(top_n=int(a.get("top_n", 8)))
    return {"error": f"Unknown tool: {name}"}


def execute_tool_json(name: str, raw_args: str) -> Any:
    try:
        parsed = json.loads(raw_args) if raw_args else {}
    except json.JSONDecodeError:
        parsed = {}
    return name, parsed
