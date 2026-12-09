import unittest
from unittest import mock

import app as server

VERSE = {
    "reference": "Yohanes 3:16",
    "abbr": "Yoh",
    "requested_translation": "tb",
    "translation": "TB",
    "text": "Karena begitu besar kasih Allah akan dunia ini.",
    "raw": {"bible": {"tb": {"copyright": {"text": "SABDAweb"}}}},
}


class ShareApiTest(unittest.TestCase):
    def setUp(self):
        server.app.config["TESTING"] = True
        self.client = server.app.test_client()
        server._share_cache.clear()

    @mock.patch.object(server, "_sabda_verse", return_value=VERSE)
    def test_verse_json(self, fetch):
        resp = self.client.get(
            "/api/verse?translation=tb&book=43&chapter=3&verse=16"
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["reference"], "Yohanes 3:16")
        self.assertEqual(data["translation"]["abbreviation"], "TB")
        self.assertEqual(data["book"]["name"], "Yohanes")
        self.assertEqual(
            data["share_url"], "https://alkitabdigital.my.id/tb/yoh/3/16"
        )
        self.assertEqual(fetch.call_count, 1)

        # Ayat yang sama dilayani dari cache, bukan dari SABDA lagi.
        self.client.get("/api/verse?translation=tb&book=43&chapter=3&verse=16")
        self.assertEqual(fetch.call_count, 1)

        # Crawler bisa memakai ETag untuk menghemat bandwidth.
        self.assertIn("max-age", resp.headers["Cache-Control"])
        etag = resp.headers["ETag"]
        self.assertTrue(etag)
        cached = self.client.get(
            "/api/verse?translation=tb&book=43&chapter=3&verse=16",
            headers={"If-None-Match": etag},
        )
        self.assertEqual(cached.status_code, 304)

    def test_invalid_translation(self):
        resp = self.client.get(
            "/api/verse?translation=xx&book=43&chapter=3&verse=16"
        )
        self.assertEqual(resp.status_code, 400)

    @mock.patch.object(server, "_sabda_verse", return_value=VERSE)
    def test_accepts_book_slug(self, _):
        data = self.client.get(
            "/api/verse?translation=tb&book=Yoh&chapter=3&verse=16"
        ).get_json()
        self.assertEqual(data["book"]["order"], 43)
        self.assertEqual(data["book"]["slug"], "yoh")

        data = self.client.get(
            "/api/verse?translation=tb&book=1sa&chapter=1&verse=1"
        ).get_json()
        self.assertEqual(data["book"]["order"], 9)

    @mock.patch.object(server, "_sabda_verse")
    def test_verse_range(self, fetch):
        def fake(book, chapter, verse, translation):
            return {
                "reference": f"Kejadian 1:{verse}",
                "text": f"Ayat {verse}.",
                "raw": {"bible": {"tb": {"copyright": {"text": "SABDAweb"}}}},
            }

        fetch.side_effect = fake
        data = self.client.get(
            "/api/verse?translation=tb&book=1&chapter=1&verse=1-3"
        ).get_json()

        self.assertEqual(data["verse"], 1)
        self.assertEqual(data["verse_end"], 3)
        self.assertEqual(data["reference"], "Kejadian 1:1\u20133")
        self.assertEqual(data["text"], "Ayat 1. Ayat 2. Ayat 3.")
        self.assertEqual(
            data["share_url"],
            "https://alkitabdigital.my.id/tb/kej/1/1-3",
        )
        self.assertEqual(fetch.call_count, 3)

    def test_invalid_book_and_chapter(self):
        for query in (
            "book=0&chapter=1&verse=1",
            "book=67&chapter=1&verse=1",
            "book=xyz&chapter=1&verse=1",
            "book=43&chapter=22&verse=1",
            "book=43&chapter=3&verse=0",
            "book=1&chapter=1&verse=3-1",
            "book=1&chapter=1&verse=1-",
            "book=1&chapter=1&verse=1-51",
        ):
            resp = self.client.get(f"/api/verse?translation=tb&{query}")
            self.assertEqual(resp.status_code, 400, query)

    @mock.patch.object(server, "_sabda_verse", side_effect=LookupError("tidak ada"))
    def test_verse_not_found(self, _):
        resp = self.client.get(
            "/api/verse?translation=tb&book=43&chapter=3&verse=99"
        )
        self.assertEqual(resp.status_code, 404)

    def test_rejects_sabda_clamped_verse(self):
        # SABDA mengembalikan ayat 1 untuk nomor ayat di luar batas pasal.
        clamped = {
            "result": {
                "isError": False,
                "structuredContent": {
                    "reference": "Yohanes 3:1",
                    "text": "Adalah seorang Farisi...",
                    "raw": {"chapter": "3", "verse": "1"},
                },
            }
        }
        with mock.patch.object(server, "_sabda_rpc", return_value=clamped):
            resp = self.client.get(
                "/api/verse?translation=tb&book=43&chapter=3&verse=99"
            )
        self.assertEqual(resp.status_code, 404)

    @mock.patch.object(server, "_sabda_verse", side_effect=OSError("down"))
    def test_upstream_error(self, _):
        resp = self.client.get(
            "/api/verse?translation=tb&book=43&chapter=3&verse=16"
        )
        self.assertEqual(resp.status_code, 502)

    @mock.patch.object(server, "_sabda_verse", return_value=VERSE)
    def test_rate_limit(self, _):
        testing = server.app.config.get("TESTING")
        limit = server.RATE_LIMIT_PER_MINUTE
        server._rate_hits.clear()
        server.RATE_LIMIT_PER_MINUTE = 1
        server.app.config["TESTING"] = False
        try:
            first = self.client.get(
                "/api/verse?translation=tb&book=43&chapter=3&verse=16"
            )
            second = self.client.get(
                "/api/verse?translation=tb&book=43&chapter=3&verse=16"
            )
            self.assertEqual(first.status_code, 200)
            self.assertEqual(second.status_code, 429)
        finally:
            server.RATE_LIMIT_PER_MINUTE = limit
            server.app.config["TESTING"] = testing
            server._rate_hits.clear()

    @mock.patch.object(server, "_sabda_verse", return_value=VERSE)
    def test_share_url_points_to_pwa_site(self, _):
        data = self.client.get(
            "/api/verse?translation=ayt&book=1&chapter=1&verse=1"
        ).get_json()
        self.assertEqual(
            data["share_url"], "https://alkitabdigital.my.id/ayt/kej/1/1"
        )


if __name__ == "__main__":
    unittest.main()
