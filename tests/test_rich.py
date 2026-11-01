"""Rich-text framing: it must never break strings that code depends on."""

import importlib.util
import os
import string
import unittest

import yaml

import strings
from strings import rich, rich_scan
from strings.rich_keys import RICH_KEYS


def fields(text):
    return sorted(
        f for _, f, _, _ in string.Formatter().parse(text) if f is not None
    )


def raw_en():
    with open("strings/langs/en.yml", encoding="utf8") as fh:
        return yaml.safe_load(fh)


class Framing(unittest.TestCase):
    def test_header_and_lines(self):
        out = rich.frame_text("Hello there.\nSecond line.", "ADMIN")
        head, *body = out.split("\n")
        self.assertTrue(head.startswith("✦ **") and head.endswith("** ✦"))
        self.assertEqual(body, ["◈ Hello there.", "◈ Second line."])

    def test_errors_get_the_warning_glyph(self):
        self.assertTrue(rich.frame_text("Failed to download.").startswith("⚠ "))
        self.assertTrue(rich.frame_text("𝗘𝗿𝗿𝗼𝗿! 𝗪𝗿𝗼𝗻𝗴 𝗨𝘀𝗮𝗴𝗲.").startswith("⚠ "))
        self.assertTrue(rich.frame_text("Music paused.").startswith("✦ "))

    def test_idempotent_and_safe_inputs(self):
        once = rich.frame_text("Hello.")
        self.assertEqual(rich.frame_text(once), once)
        for same in ("", "   ", None, "x" * 2000, "◈ already", "┌─ box"):
            self.assertEqual(rich.frame_text(same), same)

    def test_placeholders_and_markup_survive(self):
        src = "Hi {0}, **bold** `code` /skip {name}"
        out = rich.frame_text(src, "PLAYER")
        self.assertEqual(fields(out), fields(src))
        self.assertIn("**bold** `code` /skip", out)
        out.format("a", name="b")  # still a valid format string

    def test_switch_off(self):
        os.environ["RICH_TEXT"] = "False"
        try:
            self.assertFalse(rich.enabled())
            self.assertEqual(rich.say("plain"), "plain")
        finally:
            del os.environ["RICH_TEXT"]
        self.assertNotEqual(rich.say("plain"), "plain")

    def test_help_pages(self):
        out = rich.frame_help("✅**Title**\n/play - go\ntext", "PLAY COMMANDS")
        self.assertTrue(out.startswith("✦ **"))
        self.assertIn("✦ **Title**", out)
        self.assertIn("◈ /play - go", out)
        self.assertEqual(rich.frame_help(out, "PLAY COMMANDS"), out)


class LanguageFiles(unittest.TestCase):
    def test_only_message_strings_are_framed(self):
        raw = raw_en()
        en = strings.languages["en"]
        for key, original in raw.items():
            if key in RICH_KEYS:
                continue
            self.assertEqual(en[key], original, f"{key} must stay untouched")

    def test_framed_strings_keep_their_placeholders(self):
        raw = raw_en()
        for key in RICH_KEYS:
            self.assertEqual(fields(strings.languages["en"][key]), fields(raw[key]), key)

    def test_buttons_and_alerts_are_never_framed(self):
        # every key used as a button label / callback alert / dynamic lookup
        _ok, excluded = rich_scan.scan("Astraea")
        self.assertFalse(excluded & RICH_KEYS)
        for key in ("CLOSE_BUTTON", "BACK_BUTTON", "name"):
            self.assertNotIn(key, RICH_KEYS)

    def test_generated_key_list_is_current(self):
        eligible, _ = rich_scan.scan("Astraea")
        self.assertEqual(
            eligible, set(RICH_KEYS),
            "run: python -m strings.rich_scan > strings/rich_keys.py",
        )

    def test_every_language_is_framed_the_same_way(self):
        for lang, table in strings.languages.items():
            framed = [k for k in RICH_KEYS if k in table and table[k].startswith(("✦", "⚠"))]
            self.assertGreater(len(framed), 100, lang)


class ButtonColours(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location(
            "button_style", "Astraea/core/button_style.py"
        )
        self.bs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.bs)

    def test_red_and_blue_mix_without_green(self):
        r = self.bs.resolve
        self.assertEqual(r("ᴘᴀᴜsᴇ", "ADMIN Pause|1"), "danger")
        self.assertEqual(r("ʀᴇsᴜᴍᴇ", "ADMIN Resume|1"), "danger")
        self.assertEqual(r("ᴄʟᴏsᴇ", "close"), "danger")
        self.assertEqual(r("sᴋɪᴘ", "ADMIN Skip|1"), "primary")
        self.assertEqual(r("sᴜᴘᴘᴏʀᴛ"), "primary")
        self.assertEqual(r("x", style="success"), "primary")


if __name__ == "__main__":
    unittest.main()
