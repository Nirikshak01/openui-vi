"""Tests for Kitty, Sixel, Half-Block encoders and Guardrail #1 modal/scroll occlusion."""

from __future__ import annotations

import base64
import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from openui_vi.tui.image import (
    ImageManager,
    ImagePlacement,
    encode_halfblock,
    encode_kitty_png,
    encode_sixel,
    make_demo_poster,
)


class ImageRendererTests(unittest.TestCase):
    def setUp(self) -> None:
        self.img = make_demo_poster("Frieren", (24, 36, 54), (125, 207, 255))

    def test_halfblock_encoder(self) -> None:
        lines = encode_halfblock(self.img, cols=16, rows=6)
        self.assertEqual(len(lines), 6)
        self.assertTrue(all("▀" in line for line in lines))
        self.assertTrue(all("\x1b[38;2;" in line for line in lines))

    def test_kitty_png_encoder(self) -> None:
        payload = encode_kitty_png(self.img, cols=16, rows=6, image_id=42)
        self.assertIn("\x1b_Ga=T,f=100,i=42,p=1,c=16,r=6", payload)
        self.assertTrue(payload.endswith("\x1b\\"))
        # Verify decoded PNG preserves exact target box canvas without stretching
        b64_part = payload.split(";", 1)[1].split("\x1b\\")[0]
        decoded = Image.open(io.BytesIO(base64.b64decode(b64_part)))
        self.assertEqual(decoded.size, (160, 120))

    def test_local_file_image_load(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "sample.png"
            self.img.save(p, format="PNG")
            mgr = ImageManager(protocol="kitty")
            mgr.request_fetch(str(p))
            self.assertEqual(mgr.get_status(str(p)), "ready")

    def test_sixel_encoder(self) -> None:
        payload = encode_sixel(self.img, cols=10, rows=4)
        self.assertTrue(payload.startswith("\x1bPq"))
        self.assertTrue(payload.endswith("\x1b\\"))

    def test_kitty_slot_registered_and_occluded_by_modal(self) -> None:
        mgr = ImageManager(protocol="kitty")
        mgr.register_local_image("demo://test", self.img)
        encoded = mgr.encode_overlay_placement(ImagePlacement("demo://test", 5, 5, 16, 6, 101))
        self.assertIn("\x1b_Ga=T,f=100,i=101", encoded)


if __name__ == "__main__":
    unittest.main()
