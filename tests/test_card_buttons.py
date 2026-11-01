"""Play card: table caption and button layout."""

import importlib.util
import sys
import types
import unittest
from unittest import mock


def _stub(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    return m


class Btn:
    def __init__(self, text, callback_data=None, url=None):
        self.text, self.callback_data, self.url = text, callback_data, url


DB = {}
_stubs = {
    "pyrogram": _stub("pyrogram"),
    "pyrogram.types": _stub("pyrogram.types", InlineKeyboardButton=Btn),
    "config": _stub("config", SUPPORT_GROUP="https://t.me/g", SUPPORT_CHANNEL=""),
    "Astraea.misc": _stub("Astraea.misc", db=DB),
    "Astraea.utils": _stub("Astraea.utils", autoplay=types.SimpleNamespace(
        is_on=lambda c: c == 7, is_enabled=None)),
    "Astraea.utils.formatters": _stub(
        "Astraea.utils.formatters",
        time_to_seconds=lambda t: sum(
            int(x) * 60 ** i for i, x in enumerate(reversed(str(t).split(":")))),
    ),
}


def _load(name, path):
    with mock.patch.dict(sys.modules, _stubs):
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    return mod


play = _load("inline_play_t", "Astraea/utils/inline/play.py")


class Buttons(unittest.TestCase):
    def setUp(self):
        self.mod = mock.patch.dict(sys.modules, _stubs)
        self.mod.start()

    def tearDown(self):
        self.mod.stop()

    def rows(self, *a, **k):
        return [[b.text for b in r] for r in play.card_markup(*a, **k)]

    def test_layout_and_callbacks(self):
        m = play.card_markup(5, "0:00", "7:23")
        self.assertEqual(
            [[b.text for b in r] for r in m],
            [["0:00 ♡───────── 7:23"],  # Support / Updates are caption links now
             ["RESUME", "PAUSE", "SKIP", "END"],
             ["🔁 AUTOPLAY | OFF"],
             ["≑ CLOSE ≑"]],
        )
        self.assertTrue(all(b.url is None for r in m for b in r))  # no URL buttons
        self.assertEqual(m[1][3].callback_data, "ADMIN End|5")
        self.assertEqual(m[3][0].callback_data, "close")

    def test_bar_moves_and_autoplay_state(self):
        self.assertIn("♡", self.rows(7, "3:41", "7:22")[0][0])
        self.assertTrue(self.rows(7, "3:41", "7:22")[0][0].startswith("3:41 ─────♡"))
        self.assertTrue(self.rows(7, "7:22", "7:22")[0][0].endswith("─────────♡ 7:22"))
        self.assertEqual(self.rows(7)[2], ["🔁 AUTOPLAY | ON"])

    def test_bad_duration_does_not_break(self):
        self.assertEqual(self.rows(5, "0:00", "Unknown")[0], ["0:00 ♡───────── Unknown"])


class Table(unittest.TestCase):
    def test_table_is_aligned_and_escaped(self):
        with mock.patch.dict(sys.modules, {
            "config": _stub("config", SUPPORT_GROUP="", SUPPORT_CHANNEL=""),
            "Astraea.misc": _stubs["Astraea.misc"],
            "Astraea.utils": _stubs["Astraea.utils"],
            "Astraea.utils.ytsearch": _stub("Astraea.utils.ytsearch", VideosSearch=None),
        }):
            spec = importlib.util.spec_from_file_location("card_t", "Astraea/utils/card.py")
            card = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(card)
            out = card.render({"title": "Apni To Jaise Taise Guzar Jayegi <live>",
                               "dur": "7:23", "by": "ITACHI"})
        self.assertTrue(out.startswith("<pre>┌") and out.endswith("┘</pre>"))
        lines = out[5:-6].split("\n")
        self.assertEqual(len({len(x) for x in lines}), 1)  # every row same width
        self.assertIn("TITLE", lines[1])
        self.assertIn("…", lines[1])
        self.assertNotIn("<live>", out)

    def test_support_and_updates_are_links_in_the_caption(self):
        cfg = _stub("config", SUPPORT_GROUP="https://t.me/g", SUPPORT_CHANNEL="https://t.me/c")
        with mock.patch.dict(sys.modules, {
            "config": cfg,
            "Astraea.misc": _stubs["Astraea.misc"],
            "Astraea.utils": _stubs["Astraea.utils"],
            "Astraea.utils.ytsearch": _stub("Astraea.utils.ytsearch", VideosSearch=None),
        }):
            spec = importlib.util.spec_from_file_location("card_t2", "Astraea/utils/card.py")
            card = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(card)
            out = card.render({"title": "x", "dur": "1:00", "by": "me"})
        self.assertIn('<a href="https://t.me/g">SUPPORT</a>', out)
        self.assertIn('<a href="https://t.me/c">UPDATES</a>', out)
        self.assertTrue(out.index("</pre>") < out.index("SUPPORT"))


if __name__ == "__main__":
    unittest.main()
