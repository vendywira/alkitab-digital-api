import unittest

import scrape_version

HTML = """
<div>
  <p></p>
  <p><span class="paragraphtitle">Permulaan Penciptaan</span></p>
  <p><span class="reftext"><a name=v1 href="https://alkitab.mobi/ayt/Kej/1/1/">1</a></span>Pada mulanya, Allah menciptakan langit dan bumi.</p>
  <p><span class="reftext"><a name=v2 href="https://alkitab.mobi/ayt/Kej/1/2/">2</a></span>  <span data-dur="" data-begin="">Bumi tidak berbentuk &amp; kosong.<br/>Roh Allah melayang-layang.</span></p>
  <p><span class="paragraphtitle">Hari Kedua</span></p>
  <p><span class="reftext"><a name=v3 href="https://alkitab.mobi/ayt/Kej/1/3/">3</a></span>Berfirmanlah <em>Allah</em>: “Jadilah terang.”</p>
</div>
"""


class ParseChapterTest(unittest.TestCase):
    def test_verses_and_pericopes(self):
        verses, pericopes = scrape_version.parse_chapter(HTML)
        self.assertEqual([v["verse"] for v in verses], [1, 2, 3])
        self.assertEqual(verses[0]["text"], "Pada mulanya, Allah menciptakan langit dan bumi.")
        self.assertEqual(
            verses[1]["text"],
            "Bumi tidak berbentuk & kosong. Roh Allah melayang-layang.",
        )
        self.assertEqual(verses[2]["text"], "Berfirmanlah Allah: “Jadilah terang.”")
        self.assertEqual(
            pericopes,
            [[1, "Permulaan Penciptaan"], [3, "Hari Kedua"]],
        )

    def test_merged_verse_inherits_previous_text(self):
        html = (
            '<p><span class="reftext"><a name=v1>1</a></span>Pendahuluan.</p>'
            '<p><span class="reftext"><a name=v2>2</a></span>(2-3) Ayat gabungan.</p>'
            '<p><span class="reftext"><a name=v3>3</a></span></p>'
        )
        verses, _ = scrape_version.parse_chapter(html)
        self.assertEqual([v["verse"] for v in verses], [1, 2, 3])
        self.assertEqual(verses[2]["text"], "(2-3) Ayat gabungan.")

    def test_absent_verse_is_skipped_and_recorded(self):
        html = (
            '<p><span class="reftext"><a name=v1>1</a></span></p>'
            '<p><span class="reftext"><a name=v2>2</a></span>Isi ayat dua.</p>'
        )
        omitted = []
        verses, _ = scrape_version.parse_chapter(html, omitted)
        self.assertEqual([v["verse"] for v in verses], [2])
        self.assertEqual(omitted, [1])

    def test_pericope_on_absent_verse_moves_to_next_verse(self):
        html = (
            '<p><span class="paragraphtitle">Judul</span></p>'
            '<p><span class="reftext"><a name=v1>1</a></span></p>'
            '<p><span class="reftext"><a name=v2>2</a></span>Isi ayat dua.</p>'
        )
        verses, pericopes = scrape_version.parse_chapter(html)
        self.assertEqual([v["verse"] for v in verses], [2])
        self.assertEqual(pericopes, [[2, "Judul"]])

    def test_duplicate_verse_fails(self):
        with self.assertRaises(scrape_version.ScrapeError):
            scrape_version.parse_chapter(HTML + HTML)

    def test_empty_page_fails_downstream(self):
        verses, pericopes = scrape_version.parse_chapter("<div>tidak ada ayat</div>")
        self.assertEqual(verses, [])
        self.assertEqual(pericopes, [])


if __name__ == "__main__":
    unittest.main()
