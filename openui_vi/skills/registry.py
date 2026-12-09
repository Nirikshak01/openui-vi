"""Auto-discovery and natural-language routing registry for `openui_vi/skills/`."""

from __future__ import annotations

import importlib
import inspect
import pkgutil
from pathlib import Path
from typing import Any

from .base import Skill


class SkillRegistry:
    """Discovers all Skill subclasses in `openui_vi/skills/` and routes prompts."""

    def __init__(self) -> None:
        self.skills: dict[str, Skill] = {}
        self.discover()

    def discover(self) -> None:
        pkg_dir = Path(__file__).resolve().parent
        for mod_info in pkgutil.iter_modules([str(pkg_dir)]):
            if mod_info.name.startswith("_") or mod_info.name in ("base", "registry", "ttl_cache"):
                continue
            mod = importlib.import_module(f"openui_vi.skills.{mod_info.name}")
            for _, obj in inspect.getmembers(mod, inspect.isclass):
                if issubclass(obj, Skill) and obj is not Skill and not inspect.isabstract(obj):
                    inst = obj()
                    self.skills[inst.name] = inst

    def list_skills(self) -> list[Skill]:
        return [self.skills[k] for k in sorted(self.skills.keys())]

    def get(self, name: str) -> Skill | None:
        return self.skills.get(name)

    def match(self, prompt: str) -> Skill | None:
        best_skill: Skill | None = None
        best_score = 0
        for sk in self.skills.values():
            sc = sk.match_score(prompt)
            if sc > best_score:
                best_score = sc
                best_skill = sk
        return best_skill


_DEFAULT_REGISTRY: SkillRegistry | None = None


def get_registry() -> SkillRegistry:
    global _DEFAULT_REGISTRY
    if _DEFAULT_REGISTRY is None:
        _DEFAULT_REGISTRY = SkillRegistry()
    return _DEFAULT_REGISTRY
