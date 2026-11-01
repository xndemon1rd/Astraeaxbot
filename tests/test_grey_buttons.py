"""Grey (unstyled) buttons for the help categories."""

import asyncio
import importlib.util
import sys
import types
import unittest
from unittest import mock


def _load(name, path, stubs=None):
    with mock.patch.dict(sys.modules, stubs or {}):
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    return mod


bs = _load("button_style_t", "Astraea/core/button_style.py")
sent = {}


class _Resp:
    async def json(self):
        return {"ok": True}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


class _Session:
    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    def post(self, url, json=None):
        sent["payload"] = json
        return _Resp()


_aiohttp = types.ModuleType("aiohttp")
_aiohttp.ClientTimeout = lambda **k: None
_aiohttp.ClientSession = _Session
_core = types.ModuleType("Astraea.core.button_style")
_core.__dict__.update({k: getattr(bs, k) for k in dir(bs) if not k.startswith("__")})
botapi = _load(
    "botapi_t",
    "Astraea/utils/botapi.py",
    {
        "aiohttp": _aiohttp,
        "config": types.SimpleNamespace(BOT_TOKEN="t"),
        "Astraea.core.button_style": _core,
    },
)


class Grey(unittest.TestCase):
    def test_default_is_no_colour_and_rest_is_unchanged(self):
        self.assertIsNone(bs.resolve(text="Play", style="default"))
        self.assertEqual(bs.resolve(text="Play"), "primary")
        self.assertEqual(bs.resolve(text="Close", callback_data="close"), "danger")

    def test_rich_buttons(self):
        grey = botapi.callback_button("Play", "help_callback hb2", botapi.GRAY)
        blue = botapi.callback_button("Back", "hm:home")
        red = botapi.callback_button("Close", "close")
        rich = botapi.rows_to_rich([[grey, blue, red]])
        self.assertIn('data="help_callback hb2">Play', rich)  # no style attribute
        self.assertIn('data="hm:home" style="primary">Back', rich)
        self.assertIn('style="danger">Close', rich)

    def test_bot_api_payload_has_no_fake_style(self):
        rows = [[botapi.callback_button("Play", "x", botapi.GRAY),
                 botapi.url_button("Go", "https://t.me/a")]]
        ok = asyncio.run(botapi.send_styled(1, "hi", rows))
        self.assertTrue(ok)
        kb = sent["payload"]["reply_markup"]["inline_keyboard"][0]
        self.assertNotIn("style", kb[0])
        self.assertEqual(kb[1]["style"], "primary")
        self.assertEqual(rows[0][0]["style"], "default")  # input untouched


if __name__ == "__main__":
    unittest.main()
