"""DM /start video: sending, file_id reuse, and falling back on any failure."""

import importlib.util
import unittest

spec = importlib.util.spec_from_file_location("videocard", "Astraea/utils/videocard.py")
vc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vc)

URL = "https://files.catbox.moe/0tfrxw.mp4"
ROWS = [[{"text": "Help", "callback_data": "x", "style": "primary"}]]


class FakeTelegram:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    async def post(self, url, payload, timeout):
        self.calls.append((url, payload, timeout))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


OK = {"ok": True, "result": {"video": {"file_id": "FID1"}}}
REFUSED = {"ok": False, "description": "Bad Request: failed to get HTTP URL content"}


class SendVideoCard(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        vc._file_ids.clear()

    async def send(self, tg, **kw):
        return await vc.send_video_card(
            tg.post, "TOKEN", 123, "<b>hi</b>", ROWS, URL, **kw)

    async def test_sends_the_video_with_caption_and_buttons(self):
        tg = FakeTelegram([OK])
        self.assertTrue(await self.send(tg, reply_to=77))
        url, payload, _ = tg.calls[0]
        self.assertTrue(url.endswith("/botTOKEN/sendVideo"))
        self.assertEqual(payload["video"], URL)
        self.assertEqual(payload["caption"], "<b>hi</b>")
        self.assertEqual(payload["parse_mode"], "HTML")
        self.assertEqual(payload["reply_markup"], {"inline_keyboard": ROWS})
        self.assertEqual(payload["reply_parameters"]["message_id"], 77)
        self.assertTrue(payload["supports_streaming"])

    async def test_second_send_reuses_the_file_id(self):
        tg = FakeTelegram([OK, OK])
        await self.send(tg)
        await self.send(tg)
        self.assertEqual(tg.calls[0][1]["video"], URL)
        self.assertEqual(tg.calls[1][1]["video"], "FID1")      # no re-fetch

    async def test_stale_file_id_falls_back_to_the_url(self):
        vc._file_ids[URL] = "OLD"
        tg = FakeTelegram([REFUSED, OK])
        self.assertTrue(await self.send(tg))
        self.assertEqual([c[1]["video"] for c in tg.calls], ["OLD", URL])
        self.assertEqual(vc._file_ids[URL], "FID1")

    async def test_telegram_refusing_the_video_returns_false(self):
        tg = FakeTelegram([REFUSED])
        with self.assertLogs("Astraea.videocard", "WARNING"):
            self.assertFalse(await self.send(tg))
        self.assertNotIn(URL, vc._file_ids)

    async def test_a_crashed_request_returns_false(self):
        tg = FakeTelegram([RuntimeError("network down")])
        with self.assertLogs("Astraea.videocard", "ERROR"):
            self.assertFalse(await self.send(tg))

    async def test_works_when_telegram_reports_an_animation(self):
        tg = FakeTelegram([{"ok": True, "result": {"animation": {"file_id": "ANIM"}}}])
        self.assertTrue(await self.send(tg))
        self.assertEqual(vc._file_ids[URL], "ANIM")


if __name__ == "__main__":
    unittest.main()
