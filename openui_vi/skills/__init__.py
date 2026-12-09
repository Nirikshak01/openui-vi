"""Auto-discovered plugin skills for live scraping and OpenUI Lang generation."""

from .base import Skill, SkillTrace
from .registry import SkillRegistry, get_registry

__all__ = ["Skill", "SkillRegistry", "SkillTrace", "get_registry"]
