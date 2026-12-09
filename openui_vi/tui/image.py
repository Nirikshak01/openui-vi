"""Async terminal image fetcher, disk cache, and aspect-preserving Kitty / Sixel / Half-Block renderer."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PIL import Image, ImageOps

from ..config import CACHE_DIR

PANEL_BG_RGB = (22, 23, 29)
_DECODE_POOL = ThreadPoolExecutor(max_workers=3, thread_name_prefix="viframe-img")


@dataclass
class ImagePlacement:
    """An image region positioned in terminal 1-based screen coordinates."""

    url: str
    screen_row: int  # 1-based terminal row
    screen_col: int  # 1-based terminal col
    cols: int
    rows: int
    image_id: int
    alt: str = ""


def detect_protocol(preference: str = "auto") -> str:
    """Detect terminal graphics protocol: kitty | sixel | halfblock."""
    env_override = os.environ.get("OPENUI_VI_IMAGE_PROTOCOL", "").strip().lower()
    if env_override in ("kitty", "sixel", "halfblock", "none"):
        return env_override
    if preference in ("kitty", "sixel", "halfblock", "none"):
        return preference

    term = os.environ.get("TERM", "").lower()
    term_prog = os.environ.get("TERM_PROGRAM", "").lower()
    if os.environ.get("KITTY_WINDOW_ID") or "kitty" in term or term_prog in ("ghostty", "wezterm"):
        return "kitty"
    if term in ("foot", "mlterm", "yaft-256color") or "sixel" in os.environ.get("TERM_FEATURES", "").lower():
        return "sixel"
    return "halfblock"


def _fit_rgba_canvas(img: Image.Image, target_w: int, target_h: int, transparent: bool = True) -> Image.Image:
    """Resize preserving exact aspect ratio and center on a target canvas so images never stretch."""
    contained = ImageOps.contain(img.convert("RGBA"), (max(2, target_w), max(2, target_h)), Image.Resampling.LANCZOS)
    bg = (0, 0, 0, 0) if transparent else (*PANEL_BG_RGB, 255)
    canvas = Image.new("RGBA", (max(2, target_w), max(2, target_h)), bg)
    ox = (canvas.width - contained.width) // 2
    oy = (canvas.height - contained.height) // 2
    canvas.paste(contained, (ox, oy), contained)
    return canvas


def encode_halfblock(img: Image.Image, cols: int, rows: int) -> list[str]:
    """Encode a PIL Image into aspect-preserving 24-bit TrueColor Unicode half-block lines."""
    cols = max(2, cols)
    rows = max(1, rows)
    canvas = _fit_rgba_canvas(img, cols, rows * 2, transparent=False).convert("RGB")
    px = canvas.load()
    lines: list[str] = []
    for y in range(0, rows * 2, 2):
        parts: list[str] = []
        last_pair: tuple[int, int, int, int, int, int] | None = None
        for x in range(cols):
            r1, g1, b1 = px[x, y]
            r2, g2, b2 = px[x, y + 1]
            pair = (r1, g1, b1, r2, g2, b2)
            if pair != last_pair:
                parts.append(f"\x1b[38;2;{r1};{g1};{b1};48;2;{r2};{g2};{b2}m")
                last_pair = pair
            parts.append("▀")
        parts.append("\x1b[0m")
        lines.append("".join(parts))
    return lines


def encode_kitty_png(img: Image.Image, cols: int, rows: int, image_id: int) -> str:
    """Encode a PIL Image into aspect-preserving Kitty Graphics Protocol chunked PNG placement."""
    px_w = max(20, cols * 10)
    px_h = max(20, rows * 20)
    canvas = _fit_rgba_canvas(img, px_w, px_h, transparent=True)

    buf = io.BytesIO()
    canvas.save(buf, format="PNG", optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    chunk_size = 4096
    chunks = [b64[i : i + chunk_size] for i in range(0, len(b64), chunk_size)] or [""]
    out: list[str] = []
    for idx, chunk in enumerate(chunks):
        more = 1 if idx < len(chunks) - 1 else 0
        if idx == 0:
            out.append(f"\x1b_Ga=T,f=100,i={image_id},p=1,c={cols},r={rows},q=2,m={more};{chunk}\x1b\\")
        else:
            out.append(f"\x1b_Gm={more};{chunk}\x1b\\")
    return "".join(out)


def encode_sixel(img: Image.Image, cols: int, rows: int) -> str:
    """Encode a PIL Image into an aspect-preserving 64-color Sixel DCS sequence."""
    px_w = max(16, cols * 8)
    px_h = max(12, rows * 16)
    px_h = ((px_h + 5) // 6) * 6

    canvas = _fit_rgba_canvas(img, px_w, px_h, transparent=False).convert("RGB")
    pal_img = canvas.quantize(colors=64, method=Image.Quantize.MEDIANCUT)
    palette = pal_img.getpalette() or []
    pixels = pal_img.load()

    used_colors: set[int] = set()
    for y in range(px_h):
        for x in range(px_w):
            used_colors.add(pixels[x, y])

    parts: list[str] = [f'\x1bPq"1;1;{px_w};{px_h}']
    for cidx in sorted(used_colors):
        if cidx * 3 + 2 < len(palette):
            r = int(palette[cidx * 3] * 100 / 255)
            g = int(palette[cidx * 3 + 1] * 100 / 255)
            b = int(palette[cidx * 3 + 2] * 100 / 255)
            parts.append(f"#{cidx};2;{r};{g};{b}")

    for band_y in range(0, px_h, 6):
        band_colors: dict[int, list[int]] = {}
        for x in range(px_w):
            col_bits: dict[int, int] = {}
            for dy in range(6):
                cidx = pixels[x, band_y + dy]
                col_bits[cidx] = col_bits.get(cidx, 0) | (1 << dy)
            for cidx, mask in col_bits.items():
                arr = band_colors.setdefault(cidx, [0] * px_w)
                arr[x] = mask

        first_in_band = True
        for cidx, arr in band_colors.items():
            if not first_in_band:
                parts.append("$")
            first_in_band = False
            parts.append(f"#{cidx}")
            x = 0
            while x < px_w:
                val = arr[x]
                run = 1
                while x + run < px_w and arr[x + run] == val:
                    run += 1
                ch = chr(63 + val)
                if run >= 4:
                    parts.append(f"!{run}{ch}")
                else:
                    parts.append(ch * run)
                x += run
        parts.append("-")

    parts.append("\x1b\\")
    return "".join(parts)


def make_demo_poster(title: str, bg_rgb: tuple[int, int, int], accent_rgb: tuple[int, int, int]) -> Image.Image:
    """Create a sleek local telemetry graphic card image when offline."""
    from PIL import ImageDraw

    w, h = 240, 140
    img = Image.new("RGBA", (w, h), (*bg_rgb, 255))
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(bg_rgb[0] * (1 - t * 0.4) + accent_rgb[0] * (t * 0.2))
        g = int(bg_rgb[1] * (1 - t * 0.4) + accent_rgb[1] * (t * 0.2))
        b = int(bg_rgb[2] * (1 - t * 0.4) + accent_rgb[2] * (t * 0.2))
        draw.line([(0, y), (w, y)], fill=(r, g, b, 255))
    draw.rounded_rectangle([6, 6, w - 7, h - 7], radius=10, outline=(*accent_rgb, 200), width=2)
    heights = [28, 50, 38, 68, 56, 84, 62, 92, 74, 86]
    bar_w = 14
    start_x = 24
    base_y = h - 32
    for idx, bh in enumerate(heights):
        x0 = start_x + idx * (bar_w + 5)
        draw.rounded_rectangle([x0, base_y - bh, x0 + bar_w, base_y], radius=3, fill=(*accent_rgb, 225))
    draw.text((24, h - 24), title[:22], fill=(228, 228, 234, 255))
    return img


class ImageManager:
    """Non-blocking async image fetcher (HTTP/HTTPS + local paths) + disk cache + protocol encoder."""

    def __init__(
        self,
        cache_dir: Path = CACHE_DIR,
        protocol: str = "auto",
        on_loaded: Callable[[str], None] | None = None,
    ) -> None:
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            os.chmod(self.cache_dir, 0o700)
        except OSError:
            pass
        self.protocol = detect_protocol(protocol)
        self.on_loaded = on_loaded

        self._images: dict[str, Image.Image] = {}
        self._failed: set[str] = set()
        self._in_flight: set[str] = set()
        self._halfblock_cache: dict[tuple[str, int, int], list[str]] = {}
        self._url_to_id: dict[str, int] = {}
        self._next_id = 100

    def get_image_id(self, url: str) -> int:
        if url not in self._url_to_id:
            self._url_to_id[url] = self._next_id
            self._next_id += 1
        return self._url_to_id[url]

    def register_local_image(self, url: str, img: Image.Image) -> None:
        self._images[url] = img

    def get_status(self, url: str) -> str:
        if url in self._images:
            return "ready"
        if url in self._failed:
            return "error"
        return "loading"

    def get_halfblock_lines(self, url: str, cols: int, rows: int) -> list[str] | None:
        img = self._images.get(url)
        if img is None:
            return None
        key = (url, cols, rows)
        if key not in self._halfblock_cache:
            self._halfblock_cache[key] = encode_halfblock(img, cols, rows)
        return self._halfblock_cache[key]

    def encode_overlay_placement(self, placement: ImagePlacement) -> str:
        img = self._images.get(placement.url)
        if img is None:
            return ""
        if self.protocol == "kitty":
            return encode_kitty_png(img, placement.cols, placement.rows, placement.image_id)
        if self.protocol == "sixel":
            return encode_sixel(img, placement.cols, placement.rows)
        return ""

    def request_fetch(self, url: str) -> None:
        if not url or url in self._images or url in self._failed or url in self._in_flight:
            return
        if url.startswith("demo://"):
            return

        local_candidate: Path | None = None
        if url.startswith("file://"):
            local_candidate = Path(url[7:])
        elif url.startswith(("/", "./", "~/")):
            local_candidate = Path(url).expanduser()
        if local_candidate is not None:
            if local_candidate.is_file():
                try:
                    with Image.open(local_candidate) as im:
                        self._images[url] = im.copy()
                    return
                except Exception:
                    pass
            self._failed.add(url)
            return

        cache_path = self.cache_dir / hashlib.sha256(url.encode("utf-8")).hexdigest()
        if cache_path.is_file():
            try:
                with Image.open(cache_path) as im:
                    self._images[url] = im.copy()
                return
            except Exception:
                pass

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return

        self._in_flight.add(url)
        loop.create_task(self._fetch_async(url, cache_path))

    async def _fetch_async(self, url: str, cache_path: Path) -> None:
        try:
            proc = await asyncio.create_subprocess_exec(
                "curl",
                "-fsSL",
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
            raw, _ = await proc.communicate()
            if proc.returncode != 0 or not raw:
                raise RuntimeError(f"curl exited {proc.returncode}")
            cache_path.write_bytes(raw)
            loop = asyncio.get_running_loop()

            def _decode_bytes(data: bytes) -> Image.Image:
                with Image.open(io.BytesIO(data)) as im:
                    return im.copy()

            self._images[url] = await loop.run_in_executor(_DECODE_POOL, _decode_bytes, raw)
        except Exception:
            self._failed.add(url)
        finally:
            self._in_flight.discard(url)
            if self.on_loaded:
                self.on_loaded(url)
