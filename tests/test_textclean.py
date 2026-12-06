import unittest

import scrape_version
import textclean


class NoteTest(unittest.TestCase):
    def test_double_angle_note(self):
        self.assertEqual(
            textclean.clean_text("av", "<<A Psalm of David.>> LORD, hear me."),
            "A Psalm of David. LORD, hear me.",
        )

    def test_bracketed_double_angle_note(self):
        self.assertEqual(
            textclean.clean_text("av", "Amen. <<[Written from Laodicea.]>>"),
            "Amen. Written from Laodicea.",
        )

    def test_single_angle_note(self):
        self.assertEqual(textclean.notes_to_text("<[Superscription]> Text"), "Superscription Text")


class ArtifactTest(unittest.TestCase):
    def test_kjv_dash_inside_word(self):
        self.assertEqual(
            textclean.clean_text("av", "longsuffering to us–ward, joint–heirs"),
            "longsuffering to us-ward, joint-heirs",
        )

    def test_toba_em_dash(self):
        self.assertEqual(
            textclean.clean_text("toba", "Tu on ma ho! !!- Ro do ibana"),
            "Tu on ma ho! — Ro do ibana",
        )

    def test_madura_nbsp_mojibake(self):
        self.assertEqual(
            textclean.clean_text("madura", "Yakub,Â\u00a0 reng-oreng"),
            "Yakub, reng-oreng",
        )

    def test_milt_quote_mojibake(self):
        self.assertEqual(
            textclean.clean_text("milt", "Yerubaal â€™dialah Gideonâ€™"),
            "Yerubaal ’dialah Gideon’",
        )
        self.assertEqual(
            textclean.clean_text("milt", "Yebus â€“itulah Yerusalemâ€“"),
            "Yebus –itulah Yerusalem–",
        )

    def test_msg_replacement_char(self):
        self.assertEqual(
            textclean.clean_text("msg", "held sï¿½nces"), "held séances"
        )
        self.assertEqual(
            textclean.clean_text("msg", "the fiancï¿½ of his daughters"),
            "the fiancé of his daughters",
        )

    def test_ende_artifact(self):
        self.assertEqual(
            textclean.clean_text("ende", "tongkat kedjahatan !!(........)."),
            "tongkat kedjahatan.",
        )

    def test_clean_text_is_idempotent(self):
        once = textclean.clean_text("toba", "ho! !!- Ro do ibana")
        self.assertEqual(textclean.clean_text("toba", once), once)


class PlaceholderTest(unittest.TestCase):
    def test_placeholders(self):
        for text in ("[[EMPTY]]", "[KOSONG]", "[[OMITTED TEXT]]"):
            self.assertTrue(textclean.is_placeholder(text))

    def test_real_text_is_not_placeholder(self):
        self.assertFalse(textclean.is_placeholder("The pit was empty."))
        self.assertFalse(textclean.is_placeholder("[Akan tetapi, Silas tinggal.]"))


class InlinePericopeTest(unittest.TestCase):
    def test_strips_title_without_punctuation(self):
        self.assertEqual(
            textclean.strip_inline_pericope(
                "Jadi jongjong ma ia. [Binatang na Mandarat hun Laut] (13-1) Jadi huidah."
            ),
            "Jadi jongjong ma ia. (13-1) Jadi huidah.",
        )

    def test_keeps_sentence_in_brackets(self):
        text = "Bapa kami. [Karena Engkaulah yang empunya Kerajaan. Amin.]"
        self.assertEqual(textclean.strip_inline_pericope(text), text)


class ParseArtifactsTest(unittest.TestCase):
    def test_verse_note_kept_and_title_span_removed(self):
        html = (
            '<p><span class="reftext"><a name=v1>1</a></span>'
            '<<A Psalm of David.>> LORD, how are they increased!</p>'
            '<p><span class="paragraphtitle">Judul</span>'
            '<span class="reftext"><a name=v2>2</a></span>Ayat kedua.</p>'
        )
        verses, pericopes = scrape_version.parse_chapter(html, version="av")
        self.assertEqual(verses[0]["text"], "A Psalm of David. LORD, how are they increased!")
        self.assertEqual(verses[1]["text"], "Ayat kedua.")
        self.assertEqual(pericopes, [[2, "Judul"]])

    def test_placeholder_verse_recorded_as_absent(self):
        html = '<p><span class="reftext"><a name=v21>21</a></span>[[EMPTY]]</p>'
        omitted = []
        verses, _ = scrape_version.parse_chapter(html, omitted, "gnb")
        self.assertEqual(verses, [])
        self.assertEqual(omitted, [21])


class RomanSectionTest(unittest.TestCase):
    def test_split_summary_into_sections(self):
        sections = textclean.split_inline_sections(
            "I. Mula ni tano on 1. II. Na tiur 2-5. III. Jolma i 6-13."
        )
        self.assertEqual(
            sections,
            [
                ("I", "Mula ni tano on", 1, 1),
                ("II", "Na tiur", 2, 5),
                ("III", "Jolma i", 6, 13),
            ],
        )

    def test_division_and_cross_ref_removed_from_title(self):
        sections = textclean.split_inline_sections(
            "I. A. Hata sipaingot parjolo (Poda 1:8-3:35). "
            "Lumbalumba unang olo iba elaon ni parjahat 8-19."
        )
        self.assertEqual(sections[0][1], "Lumbalumba unang olo iba elaon ni parjahat")
        self.assertEqual(sections[0][2:], (8, 19))

    def test_range_after_cross_ref_uses_the_plain_range(self):
        sections = textclean.split_inline_sections(
            "I. Lumbalumba dompak harajaon Israel (9:8-10:4): "
            "Ala ni garis ni roha 8-11."
        )
        self.assertEqual(sections[0][1], "Lumbalumba dompak harajaon Israel: Ala ni garis ni roha")
        self.assertEqual(sections[0][2:], (8, 11))

    def test_strip_markers_keeps_verse_text(self):
        self.assertEqual(
            textclean.strip_section_markers(
                "(I.) Jadi raja Salomo i ma gabe raja. (5-9) (II.) Dung i dibasabasahon."
            ),
            "Jadi raja Salomo i ma gabe raja. (5-9) Dung i dibasabasahon.",
        )

    def test_markers_mid_verse_and_missing_marker(self):
        chapters = {
            "1": [
                {"verse": 1, "text": "Ende sian si Daud. (I.) Sai ramoti ma ahu."},
                {"verse": 5, "text": "(II.) On do barita."},
                {"verse": 9, "text": "Ndang adong penanda di ayat on."},
            ]
        }
        pericopes = {
            "1": [[1, "I. Hatuaon 1-4. II. Panurirangon 5-8. III. Pangidoan 9-10"]]
        }
        chapters, pericopes = textclean.expand_inline_pericopes(chapters, pericopes)
        self.assertNotIn("(I.)", chapters["1"][0]["text"])
        self.assertNotIn("(II.)", chapters["1"][1]["text"])
        self.assertEqual(
            pericopes["1"],
            [[1, "Hatuaon"], [5, "Panurirangon"], [9, "Pangidoan"]],
        )

    def test_secondary_summary_uses_relative_numbering(self):
        chapters = {
            "4": [
                {"verse": 1, "text": "(I.) Ayat pertama."},
                {"verse": 5, "text": "(I.) Blok kedua mulai di sini."},
                {"verse": 9, "text": "(II.) Bagian kedua blok."},
            ]
        }
        pericopes = {
            "4": [
                [1, "I. Bagian pertama 1-4"],
                [5, "I. Blok kedua 1-4. II. Lanjutannya 5-8"],
            ]
        }
        _, pericopes = textclean.expand_inline_pericopes(chapters, pericopes)
        self.assertEqual(
            pericopes["4"],
            [[1, "Bagian pertama"], [5, "Blok kedua"], [9, "Lanjutannya"]],
        )


if __name__ == "__main__":
    unittest.main()
