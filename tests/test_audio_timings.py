import tempfile
import unittest
from unittest import mock

import app as server

HTML = """
<audio id="passage-audio">
  <source src="https://media.sabda.org/alkitab_audio/tb_alkitabsuara/pl/mp3/cd/01_kejadian/01_kej01.mp3" type="audio/mp3"></source>
</audio>
<div id="passage-text">
  <div class="p"><span data-dur="6.54" data-begin="30.52"><sup>1</sup> Ayat satu.</span></div>
  <div class="p"><span data-dur="13.54" data-begin="37.06"><sup>2</sup> Ayat dua.</span></div>
</div>
"""


HTML_NO_TIMING = """
<audio><source src="https://media.sabda.org/alkitab_audio/bis/pl/mp3/mobile/01_kej01.mp3"></source></audio>
<div id="passage-text"><div class="p"><span><sup>1</sup> Tanpa timing.</span></div></div>
"""


class ParseTest(unittest.TestCase):
    def test_parse_begin_dur_and_mobile_url(self):
        src, verses = server.parse_audio_page(HTML, "tbsuara")
        self.assertEqual(
            src,
            "https://media.sabda.org/alkitab_audio/tb_alkitabsuara/pl/mp3/mobile/01_kejadian/01_kej01.mp3",
        )
        self.assertEqual(len(verses), 2)
        self.assertEqual(verses[0], {"verse": 1, "begin": 30.52, "end": 37.06})
        self.assertEqual(verses[1]["verse"], 2)

    def test_parse_without_timing_returns_empty(self):
        _, verses = server.parse_audio_page("<div>no timing</div>", "tbsuara")
        self.assertEqual(verses, [])

    def test_ayt_keeps_cd_url(self):
        src, _ = server.parse_audio_page(HTML, "ayt_ai")
        self.assertIn("/mp3/cd/", src)
        self.assertNotIn("/mp3/mobile/", src)


class EndpointTest(unittest.TestCase):
    def setUp(self):
        self.cache = tempfile.TemporaryDirectory()
        self.addCleanup(self.cache.cleanup)
        patcher = mock.patch.object(server, "CACHE_DIR", self.cache.name)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = server.app.test_client()

    def test_version_validation(self):
        self.assertEqual(
            self.client.get(
                "/api/audio/timings?version=TBS&book=1&chapter=1"
            ).status_code,
            400,
        )

    def test_book_validation(self):
        self.assertEqual(
            self.client.get(
                "/api/audio/timings?version=tbsuara&book=99&chapter=1"
            ).status_code,
            400,
        )

    def test_fetch_and_cache(self):
        with mock.patch.object(server, "fetch_audio_page", return_value=HTML) as fetch:
            first = self.client.get(
                "/api/audio/timings?version=tbsuara&book=1&chapter=1"
            )
            self.assertEqual(first.status_code, 200)
            payload = first.get_json()
            self.assertEqual(payload["book"], 1)
            self.assertTrue(payload["audio_url"].endswith("01_kej01.mp3"))
            self.assertEqual(len(payload["verses"]), 2)
            fetch.assert_called_once()

            second = self.client.get(
                "/api/audio/timings?version=tbsuara&book=1&chapter=1"
            )
            self.assertEqual(second.status_code, 200)
            fetch.assert_called_once()  # dari cache

    def test_source_without_timing_is_still_playable(self):
        with mock.patch.object(
            server, "fetch_audio_page", return_value=HTML_NO_TIMING
        ):
            res = self.client.get(
                "/api/audio/timings?version=bis&book=1&chapter=1"
            )
            self.assertEqual(res.status_code, 200)
            payload = res.get_json()
            self.assertEqual(payload["verses"], [])
            self.assertTrue(payload["audio_url"].endswith("01_kej01.mp3"))

    def test_upstream_failure_is_502(self):
        with mock.patch.object(server, "fetch_audio_page", side_effect=OSError("down")):
            res = self.client.get(
                "/api/audio/timings?version=tbsuara&book=1&chapter=1"
            )
            self.assertEqual(res.status_code, 502)


if __name__ == "__main__":
    unittest.main()
