"""Live web & anime/media scraper via zero-dependency async `curl` (Jikan/MAL + AniList + HTML extraction)."""

from __future__ import annotations

import asyncio
import html
import json
import re
import urllib.parse
from typing import Any

_JIKAN_BASE = "https://api.jikan.moe/v4"
_ANILIST_URL = "https://graphql.anilist.co"


def _clean_text(s: str | None, limit: int = 800) -> str:
    if not s:
        return ""
    txt = re.sub(r"<[^>]+>", " ", html.unescape(s))
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt[:limit] + ("…" if len(txt) > limit else "")


async def _curl_get_text(url: str, params: dict[str, Any] | None = None) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme}")
    if params:
        qs = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        url = f"{url}?{qs}" if qs else url
    proc = await asyncio.create_subprocess_exec(
        "curl",
        "-fsSL",
        "--proto",
        "=http,https",
        "--proto-redir",
        "=http,https",
        "--max-redirs",
        "5",
        "--max-filesize",
        "2097152",
        "--connect-timeout",
        "8",
        "-m",
        "15",
        "-A",
        "openui-vi/0.1",
        url,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, err = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(err.decode("utf-8", errors="replace").strip() or f"curl exited {proc.returncode}")
    return out.decode("utf-8", errors="replace")


async def _curl_post_json(url: str, body: dict[str, Any]) -> dict[str, Any]:
    proc = await asyncio.create_subprocess_exec(
        "curl",
        "-fsSL",
        "--connect-timeout",
        "8",
        "-m",
        "15",
        "-X",
        "POST",
        url,
        "-H",
        "Content-Type: application/json",
        "-A",
        "openui-vi/0.1",
        "--data-raw",
        json.dumps(body),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, err = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(err.decode("utf-8", errors="replace").strip() or f"curl exited {proc.returncode}")
    return json.loads(out.decode("utf-8", errors="replace"))


async def fetch_top_anime(filter_kind: str = "bypopularity", limit: int = 8, query: str | None = None) -> dict[str, Any]:
    """Fetch real top/popular/airing anime with verified poster URLs from Jikan (MAL) with AniList fallback."""
    limit = max(1, min(15, int(limit or 8)))
    try:
        if query and query.strip():
            url = f"{_JIKAN_BASE}/anime"
            params = {"q": query.strip(), "limit": limit, "order_by": "score", "sort": "desc", "sfw": "true"}
        else:
            url = f"{_JIKAN_BASE}/top/anime"
            params = {"filter": filter_kind or "bypopularity", "limit": limit, "sfw": "true"}
        payload = json.loads(await _curl_get_text(url, params))
        items = []
        for row in payload.get("data", [])[:limit]:
            images = row.get("images", {})
            jpg = images.get("jpg", {}) or images.get("webp", {})
            poster = jpg.get("image_url") or jpg.get("large_image_url") or ""
            genres = [g.get("name", "") for g in row.get("genres", []) if g.get("name")]
            studios = [s.get("name", "") for s in row.get("studios", []) if s.get("name")]
            items.append(
                {
                    "id": row.get("mal_id"),
                    "title": row.get("title_english") or row.get("title") or "Unknown",
                    "title_jp": row.get("title_japanese") or "",
                    "score": row.get("score") or 0,
                    "rank": row.get("rank"),
                    "popularity": row.get("popularity"),
                    "episodes": row.get("episodes"),
                    "status": row.get("status") or "",
                    "year": row.get("year") or (row.get("aired", {}).get("prop", {}).get("from", {}).get("year")),
                    "season": row.get("season") or "",
                    "genres": genres,
                    "studios": studios,
                    "poster_url": poster,
                    "url": row.get("url") or "",
                    "synopsis": _clean_text(row.get("synopsis"), 500),
                }
            )
        return {"source": "jikan.moe", "count": len(items), "items": items}
    except Exception as exc:
        try:
            is_airing = (filter_kind or "").lower() == "airing" and not (query and query.strip())
            status_clause = ", status: RELEASING" if is_airing else ""
            sort_mode = "TRENDING_DESC" if is_airing else "POPULARITY_DESC"
            gql = f"""
            query ($perPage: Int, $search: String) {{
              Page(page: 1, perPage: $perPage) {{
                media(type: ANIME, sort: {sort_mode}{status_clause}, search: $search, isAdult: false) {{
                  id
                  title {{ english romaji native }}
                  averageScore
                  episodes
                  status
                  seasonYear
                  season
                  genres
                  description(asHtml: false)
                  siteUrl
                  coverImage {{ large medium }}
                }}
              }}
            }}
            """
            res_json = await _curl_post_json(
                _ANILIST_URL,
                {"query": gql, "variables": {"perPage": limit, "search": query or None}},
            )
            media = res_json.get("data", {}).get("Page", {}).get("media", [])
            items = []
            for m in media:
                t = m.get("title", {})
                items.append(
                    {
                        "id": m.get("id"),
                        "title": t.get("english") or t.get("romaji") or "Unknown",
                        "title_jp": t.get("native") or "",
                        "score": round((m.get("averageScore") or 0) / 10.0, 2),
                        "episodes": m.get("episodes"),
                        "status": m.get("status") or "",
                        "year": m.get("seasonYear"),
                        "season": m.get("season") or "",
                        "genres": m.get("genres") or [],
                        "poster_url": (m.get("coverImage") or {}).get("large") or "",
                        "url": m.get("siteUrl") or "",
                        "synopsis": _clean_text(m.get("description"), 500),
                    }
                )
            return {"source": "anilist.co", "count": len(items), "items": items}
        except Exception as exc2:
            return {"error": f"Anime fetch failed: {exc}; fallback failed: {exc2}", "items": []}


async def get_anime_details(anime_id: int | str, source: str = "") -> dict[str, Any]:
    """Fetch full details for a single anime by AniList/MAL ID (or search by title if non-numeric)."""
    if not str(anime_id).isdigit():
        res = await fetch_top_anime(query=str(anime_id), limit=1)
        items = res.get("items") or []
        return items[0] if items else {"error": f"No anime found for {anime_id}"}

    if source == "anilist.co":
        try:
            gql = """
            query ($id: Int) {
              Media(id: $id, type: ANIME) {
                id
                title { english romaji native }
                averageScore
                episodes
                duration
                status
                seasonYear
                season
                genres
                studios(isMain: true) { nodes { name } }
                description(asHtml: false)
                siteUrl
                coverImage { extraLarge large medium }
              }
            }
            """
            res_json = await _curl_post_json(_ANILIST_URL, {"query": gql, "variables": {"id": int(anime_id)}})
            m = res_json.get("data", {}).get("Media") or {}
            if m:
                t = m.get("title", {})
                studios = [n.get("name", "") for n in ((m.get("studios") or {}).get("nodes") or []) if n.get("name")]
                return {
                    "id": m.get("id"),
                    "source": "anilist.co",
                    "title": t.get("english") or t.get("romaji") or "Unknown",
                    "title_jp": t.get("native") or "",
                    "score": round((m.get("averageScore") or 0) / 10.0, 2),
                    "episodes": m.get("episodes"),
                    "duration": f"{m['duration']} min" if m.get("duration") else "",
                    "status": m.get("status") or "",
                    "aired": f"{m.get('season') or ''} {m.get('seasonYear') or ''}".strip(),
                    "genres": m.get("genres") or [],
                    "studios": studios,
                    "poster_url": (m.get("coverImage") or {}).get("extraLarge") or (m.get("coverImage") or {}).get("large") or "",
                    "url": m.get("siteUrl") or "",
                    "synopsis": _clean_text(m.get("description"), 1400),
                }
        except Exception as exc:
            return {"error": str(exc)}

    try:
        row = json.loads(await _curl_get_text(f"{_JIKAN_BASE}/anime/{anime_id}/full")).get("data", {})
        images = row.get("images", {})
        jpg = images.get("jpg", {}) or images.get("webp", {})
        return {
            "id": row.get("mal_id"),
            "title": row.get("title_english") or row.get("title") or "Unknown",
            "title_jp": row.get("title_japanese") or "",
            "score": row.get("score") or 0,
            "scored_by": row.get("scored_by") or 0,
            "rank": row.get("rank"),
            "popularity": row.get("popularity"),
            "members": row.get("members"),
            "episodes": row.get("episodes"),
            "duration": row.get("duration") or "",
            "rating": row.get("rating") or "",
            "status": row.get("status") or "",
            "aired": (row.get("aired") or {}).get("string") or "",
            "genres": [g.get("name", "") for g in row.get("genres", []) if g.get("name")],
            "themes": [g.get("name", "") for g in row.get("themes", []) if g.get("name")],
            "studios": [s.get("name", "") for s in row.get("studios", []) if s.get("name")],
            "poster_url": jpg.get("large_image_url") or jpg.get("image_url") or "",
            "trailer_url": (row.get("trailer") or {}).get("url") or "",
            "url": row.get("url") or "",
            "synopsis": _clean_text(row.get("synopsis"), 1400),
            "background": _clean_text(row.get("background"), 500),
        }
    except Exception as exc:
        return {"error": str(exc)}


def _extract_meta(body: str, key: str) -> str:
    patterns = (
        rf'<meta[^>]+(?:property|name)=["\']{re.escape(key)}["\'][^>]+content=["\']([^"\']+)["\']',
        rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']{re.escape(key)}["\']',
    )
    for pat in patterns:
        m = re.search(pat, body, re.IGNORECASE)
        if m:
            return _clean_text(m.group(1), 400)
    return ""


async def fetch_webpage(url: str, max_chars: int = 4000) -> dict[str, Any]:
    """Fetch a public HTTP/HTTPS webpage and extract OpenGraph metadata, headings, images, and clean text."""
    if not url.startswith(("http://", "https://")):
        return {"error": "Only http:// and https:// URLs are supported"}
    try:
        body = await _curl_get_text(url)
        m_title = re.search(r"<title[^>]*>(.*?)</title>", body, re.IGNORECASE | re.DOTALL)
        og_title = _extract_meta(body, "og:title")
        title = og_title or (_clean_text(m_title.group(1), 200) if m_title else url)
        description = _extract_meta(body, "og:description") or _extract_meta(body, "description")
        og_image = _extract_meta(body, "og:image")

        headings = [
            _clean_text(h, 120)
            for h in re.findall(r"<h[12][^>]*>(.*?)</h[12]>", body, re.IGNORECASE | re.DOTALL)[:8]
        ]
        headings = [h for h in headings if h]

        imgs = re.findall(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', body, re.IGNORECASE)[:8]
        if og_image and og_image.startswith(("http://", "https://")) and og_image not in imgs:
            imgs.insert(0, og_image)

        cleaned = re.sub(r"<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", body, flags=re.IGNORECASE | re.DOTALL)
        text = _clean_text(cleaned, max_chars)
        return {
            "url": url,
            "title": title,
            "description": description,
            "headings": headings,
            "images": imgs[:8],
            "text": text,
        }
    except Exception as exc:
        return {"url": url, "error": str(exc)}


async def fetch_hackernews(limit: int = 8) -> dict[str, Any]:
    """Fetch top Hacker News stories via the official Firebase JSON API."""
    limit = max(1, min(15, int(limit or 8)))
    try:
        ids = json.loads(await _curl_get_text("https://hacker-news.firebaseio.com/v0/topstories.json"))[:limit]
        stories = await asyncio.gather(
            *(_curl_get_text(f"https://hacker-news.firebaseio.com/v0/item/{sid}.json") for sid in ids),
            return_exceptions=True,
        )
        items: list[dict[str, Any]] = []
        for raw in stories:
            if isinstance(raw, Exception):
                continue
            row = json.loads(raw)
            if not isinstance(row, dict) or not row.get("title"):
                continue
            story_url = row.get("url") or f"https://news.ycombinator.com/item?id={row.get('id')}"
            domain = urllib.parse.urlparse(story_url).netloc.replace("www.", "") or "news.ycombinator.com"
            items.append(
                {
                    "id": row.get("id"),
                    "title": str(row.get("title")),
                    "by": str(row.get("by") or ""),
                    "score": int(row.get("score") or 0),
                    "comments": int(row.get("descendants") or 0),
                    "domain": domain,
                    "url": story_url,
                }
            )
        return {"source": "hacker-news", "count": len(items), "items": items}
    except Exception as exc:
        return {"error": str(exc), "items": []}
