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
