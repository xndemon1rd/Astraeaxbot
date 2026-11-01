"""The glass player card image."""

import importlib.util
import io
import unittest

from PIL import Image

spec = importlib.util.spec_from_file_location("playercard", "Astraea/utils/playercard.py")
pc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pc)


def art(color=(200, 60, 40), size=(480, 360)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "JPEG")
    return buf.getvalue()


def open_png(data):
    img = Image.open(io.BytesIO(data))
    img.load()
    return img


class Render(unittest.TestCase):
    def test_png_of_the_expected_size(self):
        img = open_png(pc.render_card("Syndrom", "Viktor Sheen", art(), 152, 48))
        self.assertEqual(img.format, "PNG")
        self.assertEqual(img.size, (pc.W, pc.H))
        self.assertEqual(img.mode, "RGB")        # Telegram needs an opaque photo

    def test_card_follows_the_song(self):
        a = pc.render_card("Song A", "Artist A", art((200, 60, 40)), 100, 0)
        b = pc.render_card("Song B", "Artist B", art((30, 90, 200)), 100, 0)
        self.assertNotEqual(a, b)

    def test_progress_moves_the_bar(self):
        start = pc.render_card("S", "A", art(), 200, 0)
        later = pc.render_card("S", "A", art(), 200, 100)
        self.assertNotEqual(start, later)

    def test_never_fails_on_bad_input(self):
        for kwargs in (
            dict(title="", artist="", art_bytes=None, duration=0),
            dict(title=None, artist=None, art_bytes=b"not an image", duration=None),
            dict(title="गाना 🎵 मेरा", artist="कलाकार", art_bytes=art(size=(100, 100)), duration=99),
            dict(title="x" * 400, artist="y" * 400, art_bytes=art(), duration=10**6, elapsed=10**7),
        ):
            self.assertEqual(open_png(pc.render_card(**kwargs)).size, (pc.W, pc.H))


class Helpers(unittest.TestCase):
    def test_time_formats(self):
        self.assertEqual(pc.fmt_time(48), "0:48")
        self.assertEqual(pc.fmt_time(152), "2:32")
        self.assertEqual(pc.fmt_time(3723), "1:02:03")
        self.assertEqual(pc.fmt_time(None), "0:00")

    def test_duration_parsing(self):
        self.assertEqual(pc.parse_duration("2:32"), 152)
        self.assertEqual(pc.parse_duration("1:02:03"), 3723)
        for bad in (None, "", "Live", "abc:1"):
            self.assertEqual(pc.parse_duration(bad), 0)

    def test_artist_cleanup(self):
        self.assertEqual(pc.clean_artist("Viktor Sheen - Topic"), "Viktor Sheen")
        self.assertEqual(pc.clean_artist(None), "Unknown artist")

    def test_fit_adds_an_ellipsis_only_when_needed(self):
        img = Image.new("RGB", (10, 10))
        from PIL import ImageDraw
        d = ImageDraw.Draw(img)
        font = pc._font("Inter-SemiBold.otf", 62)
        self.assertEqual(pc._fit(d, "Short", font, 10**6), "Short")
        cut = pc._fit(d, "word " * 40, font, 600)
        self.assertTrue(cut.endswith("…"))
        self.assertLessEqual(pc._width(d, cut, font), 600)


if __name__ == "__main__":
    unittest.main()


class LiquidBackground(unittest.TestCase):
    def test_uses_the_liquid_glass_asset(self):
        import os
        self.assertTrue(os.path.isfile("assets/player_card_bg.png"))
        self.assertIsNotNone(pc._asset_background())
        self.assertEqual(Image.open("assets/player_card_bg.png").size, (pc.W, pc.H))

    def test_the_glass_is_the_same_for_every_song(self):
        a = open_png(pc.render_card("Song A", "Artist A", art((200, 60, 40)), 100, 0))
        b = open_png(pc.render_card("Song B", "Artist B", art((30, 90, 200)), 100, 0))
        # bottom strip (control ring, icons) holds no per-song details
        strip = (0, 470, pc.W, pc.H)
        self.assertEqual(a.crop(strip).tobytes(), b.crop(strip).tobytes())
        # the top-left (artwork, title) differs
        self.assertNotEqual(a.crop((0, 40, 700, 260)).tobytes(), b.crop((0, 40, 700, 260)).tobytes())

    def test_falls_back_without_the_asset(self):
        saved = dict(pc._bg_cache)
        pc._bg_cache["bg"] = None
        try:
            self.assertEqual(open_png(pc.render_card("S", "A", art(), 60, 5)).size, (pc.W, pc.H))
        finally:
            pc._bg_cache.clear()
            pc._bg_cache.update(saved)


class CacheNames(unittest.TestCase):
    def test_cache_file_is_versioned_so_old_designs_are_never_reused(self):
        path = pc.card_path("dQw4w9WgXcQ")
        self.assertIn(pc.CARD_VERSION, path)
        self.assertNotEqual(path, "cache/dQw4w9WgXcQ_card.png")
