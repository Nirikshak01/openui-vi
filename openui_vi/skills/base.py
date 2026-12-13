"""Base Skill contract and trace callback types."""

from __future__ import annotations

from abc import ABC, abstractmethod
import re
from typing import Any, Callable


SkillTrace = Callable[[str], None]


class Skill(ABC):
    """Plugin skill: auto-discovered from `openui_vi/skills/*.py`."""

    name: str = "base"
    description: str = ""
    triggers: tuple[str, ...] = ()

    def match_score(self, prompt: str) -> int:
        """Return match score (>0) for natural-language routing using word boundaries."""
        low = prompt.lower()
        score = 0
        for trig in self.triggers:
            t = trig.lower()
            if t.startswith(("http", ":", "/")) or t.endswith(" "):
                if t in low:
                    score += 12 + len(t)
            else:
                if re.search(r"\b" + re.escape(t) + r"\b", low):
                    score += 10 + len(t)
        return score

    @abstractmethod
    async def fetch(self, query: str, trace: SkillTrace | None = None) -> dict[str, Any]:
        """Fetch live data from API or structured scrape."""

    @abstractmethod
    def render(self, data: dict[str, Any]) -> str:
        """Render fetched data into valid OpenUI Lang 1.0."""

    async def detail(
        self,
        item_id: str,
        title: str = "",
        source: str = "",
        trace: SkillTrace | None = None,
    ) -> dict[str, Any]:
        """Fetch detailed data for a single item on drill-down (no LLM required)."""
        return {"id": item_id, "title": title, "source": source}

    def render_detail(self, data: dict[str, Any]) -> str:
        """Render drill-down item details into valid OpenUI Lang 1.0."""
        import json as _json
        title = str(data.get("title") or data.get("id") or "Details")
        subtitle = str(data.get("source") or self.name)
        body = str(data.get("synopsis") or data.get("summary") or _json.dumps(data, indent=2)[:1200])
        return f"""root = Card([hdr, body, back])
hdr = CardHeader({_json.dumps(title)}, {_json.dumps(subtitle)})
body = MarkDownRenderer({_json.dumps(body)})
back = Button("Back", @ToAssistant("back"), "secondary")"""
