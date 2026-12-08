"""Read-only system metrics, clipboard copy, and safe URL opener."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any


def get_system_metrics(top_n: int = 8) -> dict[str, Any]:
    """Read-only Linux/POSIX system stats and top processes by RSS/CPU."""
    load1, load5, load15 = (0.0, 0.0, 0.0)
    if hasattr(os, "getloadavg"):
        try:
            load1, load5, load15 = os.getloadavg()
        except OSError:
            pass

    mem_total_mb = 0
    mem_avail_mb = 0
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        for line in meminfo.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("MemTotal:"):
                mem_total_mb = int(line.split()[1]) // 1024
            elif line.startswith("MemAvailable:"):
                mem_avail_mb = int(line.split()[1]) // 1024
    mem_used_mb = max(0, mem_total_mb - mem_avail_mb)
    mem_pct = round((mem_used_mb / mem_total_mb) * 100.0, 1) if mem_total_mb else 0.0

    disk = shutil.disk_usage("/")
    disk_total_gb = round(disk.total / (1024**3), 1)
    disk_used_gb = round(disk.used / (1024**3), 1)
    disk_pct = round((disk.used / disk.total) * 100.0, 1) if disk.total else 0.0

    uptime_sec = 0.0
    up_file = Path("/proc/uptime")
    if up_file.is_file():
        try:
            uptime_sec = float(up_file.read_text().split()[0])
        except Exception:
            pass

    procs: list[dict[str, Any]] = []
    try:
        res = subprocess.run(
            ["ps", "-eo", "pid,comm,pcpu,pmem,rss", "--sort=-pcpu"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        for line in res.stdout.splitlines()[1 : top_n + 1]:
            parts = line.split()
            if len(parts) >= 5:
                procs.append(
                    {
                        "pid": int(parts[0]),
                        "name": parts[1],
                        "cpu": float(parts[2]),
                        "mem": float(parts[3]),
                        "rss_mb": round(int(parts[4]) / 1024.0, 1),
                    }
                )
    except Exception:
        pass

    return {
        "hostname": platform.node(),
        "os": f"{platform.system()} {platform.release()}",
        "cpu_count": os.cpu_count() or 1,
        "load_avg": [round(load1, 2), round(load5, 2), round(load15, 2)],
        "memory": {"used_mb": mem_used_mb, "total_mb": mem_total_mb, "percent": mem_pct},
        "disk": {"used_gb": disk_used_gb, "total_gb": disk_total_gb, "percent": disk_pct},
        "uptime_hours": round(uptime_sec / 3600.0, 1),
        "timestamp": time.strftime("%H:%M:%S"),
        "processes": procs,
    }


def copy_to_clipboard(text: str) -> bool:
    for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"], ["pbcopy"]):
        if shutil.which(cmd[0]):
            try:
                subprocess.run(cmd, input=text, text=True, timeout=2, check=True)
                return True
            except Exception:
                pass
    return False


def open_url(url: str) -> bool:
    if not url.startswith(("http://", "https://")):
        return False
    for opener in ("xdg-open", "open"):
        if shutil.which(opener):
            try:
                subprocess.Popen([opener, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
            except Exception:
                pass
    return False
