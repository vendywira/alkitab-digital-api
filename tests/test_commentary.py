import unittest
from unittest import mock

import app as server

NOTE = (
    '<h3>Percakapan dengan Nikodemus</h3>'
    '<ul type="none">'
    '<li>I. Kasih Allah <b>besar</b>.</li>'
    '<li>II. Lihat <vref book="43" vers="3:1-21">3:1-21</vref>.'
    '<ul type="none"><li>(1) Anak yang tunggal.</li></ul></li>'
    '</ul>'
)


def rpc(note=NOTE):
    return {
        "result": {
            "isError": False,
            "structuredContent": {
                "command": "tafsiran",
                "raw": {
                    "text": {
                        "results": {
                            "su": {
                                "data": {
                                    "results": {
                                        "26137": {
                                            "res": {
                                                "26137": {"texts": {"note": note}}
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                },
            },
        }
    }


class HtmlToBlocksTest(unittest.TestCase):
    def test_headings_and_outline_depth(self):
        blocks = server.html_to_blocks(NOTE)
        self.assertEqual(blocks[0], {
            "type": "heading",
            "text": "Percakapan dengan Nikodemus",
            "depth": 0,
        })
        self.assertEqual(blocks[1]["text"], "I. Kasih Allah besar.")
        self.assertEqual(blocks[1]["depth"], 0)
        self.assertEqual(blocks[2]["text"], "II. Lihat 3:1-21.")
        self.assertEqual(blocks[3]["text"], "(1) Anak yang tunggal.")
        self.assertEqual(blocks[3]["depth"], 1)
        # Penanda daftar dari sumber dipertahankan, bullet buatan tidak ada.
        self.assertFalse(any(b["text"].startswith("•") for b in blocks))
        self.assertFalse(any("<" in b["text"] for b in blocks))

    def test_drops_lost_marker_artifact(self):
        blocks = server.html_to_blocks(
            '<ul type="none"><li>. Inilah seorang Farisi.</li>'
            '<li>I. Penomoran asli dipertahankan.</li></ul>'
        )
        self.assertEqual(blocks[0]["text"], "Inilah seorang Farisi.")
        self.assertEqual(blocks[1]["text"], "I. Penomoran asli dipertahankan.")

    def test_decodes_entities_and_drops_scripts(self):
        blocks = server.html_to_blocks(
            "<p>Roti &amp; anggur.</p><script>alert(1)</script>"
        )
        self.assertEqual(blocks[0]["text"], "Roti & anggur.")
        self.assertFalse(any("alert" in b["text"] for b in blocks))


class CommentaryApiTest(unittest.TestCase):
    def setUp(self):
        server.app.config["TESTING"] = True
        self.client = server.app.test_client()
        server._commentary_cache.clear()

    @mock.patch.object(server, "_sabda_rpc", return_value=rpc())
    def test_commentary_json(self, rpc_call):
        resp = self.client.get("/api/commentary?book=43&chapter=3&verse=16")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["reference"], "Yohanes 3:16")
        self.assertEqual(data["book"]["name"], "Yohanes")
        self.assertEqual(data["blocks"][0]["type"], "heading")
        self.assertTrue(
            any("Kasih Allah besar." in b["text"] for b in data["blocks"])
        )
        self.assertNotIn("text", data)

        # Cache: ayat sama tidak memanggil SABDA lagi.
        self.client.get("/api/commentary?book=43&chapter=3&verse=16")
        self.assertEqual(rpc_call.call_count, 1)

    @mock.patch.object(server, "_sabda_rpc", return_value=rpc(note=""))
    def test_empty_commentary(self, _):
        resp = self.client.get("/api/commentary?book=43&chapter=3&verse=16")
        self.assertEqual(resp.status_code, 404)

    def test_invalid_params(self):
        for query in (
            "book=0&chapter=1&verse=1",
            "book=43&chapter=99&verse=1",
            "book=43&chapter=3&verse=0",
            "book=x&chapter=3&verse=16",
        ):
            resp = self.client.get(f"/api/commentary?{query}")
            self.assertEqual(resp.status_code, 400, query)

    @mock.patch.object(server, "_sabda_rpc", side_effect=OSError("down"))
    def test_upstream_error(self, _):
        resp = self.client.get("/api/commentary?book=43&chapter=3&verse=16")
        self.assertEqual(resp.status_code, 502)


if __name__ == "__main__":
    unittest.main()
