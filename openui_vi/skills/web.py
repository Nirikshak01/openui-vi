"""Generic Web skill: `:open <url>` or URLs in chat -> readable summary + extracted images."""

from __future__ import annotations

import json
import re
from typing import Any

from ..tools.scraper import fetch_webpage
from .base import Skill, SkillTrace
from .ttl_cache import GLOBAL_CACHE

_URL_RE = re.compile(r"https?://[^\s]+", re.I)


class WebSkill(Skill):
    name = "web"
    description = "Fetch any public http/https URL (`:open <url>`) into a clean readable summary & image gallery"
    triggers = ("http://", "https://", ":open ", "scrape ", "webpage", "website")

    async def fetch(self, query: str, trace: SkillTrace | None = None) -> dict[str, Any]:
        m = _URL_RE.search(query)
        if not m:
            return {"error": "No http/https URL found in prompt."}
        url = m.group(0).rstrip(".,;)")
        cached = GLOBAL_CACHE.get(f"web:{url}")
        if cached is not None:
            if trace:
                trace(f"Cache hit -> {url}")
            return cached

        if trace:
            trace(f"Fetching webpage {url}...")
        data = await fetch_webpage(url, max_chars=2500)
        if not data.get("error"):
            GLOBAL_CACHE.set(f"web:{url}", data, ttl=120.0)
        if trace:
            trace(f"Extracted {len(data.get('text', ''))} chars & {len(data.get('images', []))} images")
        return data

    def render(self, data: dict[str, Any]) -> str:
        if data.get("error"):
            return f'root = Card([Callout("error", "Web Fetch Failed", {json.dumps(str(data["error"]))})])'

        title = str(data.get("title") or data.get("url") or "Webpage")
        url = str(data.get("url") or "")
        desc = str(data.get("description") or "")
        headings = [str(h) for h in (data.get("headings") or [])[:5]]
        text = str(data.get("text") or "")
        imgs = [{"src": u, "alt": title} for u in (data.get("images") or [])[:4]]

        summary_md = (f"> {desc}\n\n" if desc else "")
        if headings:
            summary_md += "**Sections:** " + " · ".join(headings) + "\n\n"
        summary_md += text

        gallery_stmt = f"gal = ImageGallery({json.dumps(imgs)})" if imgs else 'gal = TextContent("No images extracted.", "small")'
        return f"""root = Card([hdr, actions, div1, body, div2, gal])
hdr = CardHeader({json.dumps(title)}, {json.dumps(url)})
actions = Buttons([Button("Open in Browser", @OpenUrl({json.dumps(url)}), "secondary"), Button("Copy URL", @CopyToClipboard({json.dumps(url)}), "secondary")], "row")
div1 = Divider("Readable Summary")
body = MarkDownRenderer({json.dumps(summary_md)})
div2 = Divider("Extracted Images")
{gallery_stmt}"""
