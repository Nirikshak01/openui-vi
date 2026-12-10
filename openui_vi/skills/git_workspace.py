"""Local Git Workspace skill: live branch, status, and recent commits in OpenUI Lang."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from .base import Skill, SkillTrace


async def _run_git(*args: str) -> str:
    proc = await asyncio.create_subprocess_exec(
        "git",
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, _ = await proc.communicate()
    if proc.returncode != 0:
        return ""
    return out.decode("utf-8", errors="replace").strip()


class GitWorkspaceSkill(Skill):
    name = "git"
    description = "Inspect current repository branch, working tree status, and recent commits"
    triggers = ("git status", "git log", "repo status", "this repo", "commits", "branches")

    async def fetch(self, query: str, trace: SkillTrace | None = None) -> dict[str, Any]:
        if trace:
            trace("Inspecting local git repository...")
        branch, status_raw, log_raw = await asyncio.gather(
            _run_git("rev-parse", "--abbrev-ref", "HEAD"),
            _run_git("status", "--short"),
            _run_git("log", "-n", "6", "--pretty=format:%h|%an|%ar|%s"),
        )
        if not branch:
            return {"error": "Current directory is not a git repository."}
        commits = []
        for line in log_raw.splitlines():
            parts = line.split("|", 3)
            if len(parts) == 4:
                commits.append({"hash": parts[0], "author": parts[1], "when": parts[2], "subject": parts[3]})
        changed = [ln.strip() for ln in status_raw.splitlines() if ln.strip()]
        return {"branch": branch, "changed": changed, "commits": commits}

    def render(self, data: dict[str, Any]) -> str:
        if data.get("error"):
            return f'root = Card([Callout("warning", "Git Workspace", {json.dumps(str(data["error"]))})])'
        branch = data.get("branch", "main")
        changed = data.get("changed") or []
        commits = data.get("commits") or []
        rows_json = json.dumps(commits)
        status_msg = f"{len(changed)} uncommitted change(s)" if changed else "Clean working tree"
        tone = "warning" if changed else "success"
        return f"""root = Card([hdr, stat, div, tbl])
hdr = CardHeader({json.dumps(f"Git Workspace ({branch})")}, "Local repository telemetry")
stat = Callout({json.dumps(tone)}, "Working Tree", {json.dumps(status_msg)})
div = Divider("Recent Commits")
rows = {rows_json}
tbl = Table([Col("Hash", rows.hash), Col("Author", rows.author), Col("When", rows.when), Col("Message", rows.subject)])"""
