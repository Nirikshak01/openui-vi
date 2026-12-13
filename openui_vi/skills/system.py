"""System & Ops skill: live /proc CPU, RAM, disk, load, and top running processes."""

from __future__ import annotations

import json
from typing import Any

from ..tools.system import get_system_metrics
from .base import Skill, SkillTrace
from .ttl_cache import GLOBAL_CACHE


class SystemSkill(Skill):
    name = "system"
    description = "Live host CPU load, RAM/disk usage, top processes, and telemetry charts"
    triggers = (
        "system metrics",
        "host system",
        "system info",
        "top processes",
        "processes",
        "cpu",
        "ram",
        "memory usage",
        "disk usage",
        "control center",
        "diagnostics",
    )

    async def fetch(self, query: str, trace: SkillTrace | None = None) -> dict[str, Any]:
        cached = GLOBAL_CACHE.get("system:metrics")
        if cached is not None:
            if trace:
                trace("Cache hit -> loaded /proc telemetry")
            return cached
        if trace:
            trace("scraping /proc")
        try:
            data = get_system_metrics(top_n=8)
            if trace:
                trace(f"Collected {len(data.get('processes', []))} processes from {data.get('hostname', 'host')}")
            data["source"] = "/proc"
            GLOBAL_CACHE.set("system:metrics", data, ttl=5.0)
            return data
        except Exception as exc:
            return {"source": "/proc", "error": str(exc)}

    def render(self, data: dict[str, Any]) -> str:
        if data.get("error"):
            return f'root = Card([Callout("error", "System Telemetry Failed", {json.dumps(str(data["error"]))})])'
        mem = data.get("memory", {})
        disk = data.get("disk", {})
        procs = data.get("processes", [])
        load_avg = data.get("load_avg", [0, 0, 0])
        host_sub = f"{data.get('hostname', 'host')}  ·  {data.get('os', '')}  ·  Uptime {data.get('uptime_hours', 0)}h  ·  {data.get('timestamp', '')}"
        return f"""root = Card([hdr, kpis, bars, div1, tabs])
hdr = CardHeader("System Control Center (/proc)", {json.dumps(host_sub)})
procs = {json.dumps(procs)}
kpis = Grid([Metric("CPU Load (1m)", {json.dumps(str(load_avg[0]))}, {json.dumps(f"{data.get('cpu_count', 1)} Cores")}, "up"), Metric("RAM Usage", {json.dumps(f"{mem.get('percent', 0)}%")}, {json.dumps(f"{mem.get('used_mb', 0)}/{mem.get('total_mb', 0)} MB")}, "neutral"), Metric("Disk /", {json.dumps(f"{disk.get('percent', 0)}%")}, {json.dumps(f"{disk.get('used_gb', 0)}/{disk.get('total_gb', 0)} GB")}, "neutral")], 3)
bars = Stack([Progress("Memory Pressure", {mem.get('percent', 0)}, 100), Progress("Disk Usage", {disk.get('percent', 0)}, 100)], "column", "s")
div1 = Divider("Live Telemetry")
tabs = Tabs([t_tbl, t_chart, t_flow])
t_tbl = TabItem("procs", "Top Processes", [Table([Col("PID", procs.pid), Col("Process", procs.name), Col("CPU %", procs.cpu), Col("RAM %", procs.mem), Col("RSS MB", procs.rss_mb)])])
t_chart = TabItem("chart", "CPU Share", [HorizontalBarChart(procs.name, [Series("CPU %", procs.cpu)])])
t_flow = TabItem("flow", "Pipeline Flow", [Flow([["proc", "skill", "metrics"], ["skill", "lang", "OpenUI"], ["lang", "tui", "ANSI/Kitty"]], [["proc", "/proc"], ["skill", "SystemSkill"], ["lang", "Parser"], ["tui", "viframe"]], "LR")])"""
