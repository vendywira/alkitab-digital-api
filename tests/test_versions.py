import json
import os
import unittest

import versions

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VALID = {"PL", "PB"}


def assert_testaments(test, audio, where):
    value = audio.get("testaments")
    test.assertIsInstance(value, list, f"{where}: testaments harus list")
    test.assertTrue(value, f"{where}: testaments kosong")
    test.assertLessEqual(set(value), VALID, f"{where}: testaments tidak valid")
    test.assertEqual(len(value), len(set(value)), f"{where}: testaments duplikat")


class VersionsAudioTest(unittest.TestCase):
    """Kontrak blok audio: klien memakai `testaments` untuk menyembunyikan audio
    di perjanjian yang tidak tersedia (bukan hanya menandai seluruh versi)."""

    def test_setiap_audio_memublikasikan_testaments(self):
        for version, meta in versions.VERSIONS.items():
            audio = meta.get("audio")
            if not audio:
                continue
            assert_testaments(self, audio, version)

    def test_cakupan_yang_menentukan(self):
        self.assertEqual(versions.VERSIONS["toraja"]["audio"]["testaments"], ["PB"])
        self.assertIn("PL", versions.VERSIONS["toba"]["audio"]["testaments"])
        self.assertIn("PL", versions.VERSIONS["av"]["audio"]["testaments"])

    def test_toraja_hanya_matius(self):
        audio = versions.VERSIONS["toraja"]["audio"]
        self.assertEqual(audio.get("books"), [40])

    def test_books_hanya_berisi_kitab_kanonik(self):
        for version, meta in versions.VERSIONS.items():
            books = (meta.get("audio") or {}).get("books")
            if books is None:
                continue
            self.assertTrue(books, f"{version}: books kosong")
            self.assertEqual(len(books), len(set(books)), f"{version}: duplikat")
            self.assertTrue(
                all(isinstance(b, int) and 1 <= b <= 66 for b in books),
                f"{version}: nomor kitab tidak valid",
            )

    def test_manifest_default_memublikasikan_testaments(self):
        path = os.path.join(BASE_DIR, "data", "output", "manifest.json")
        with open(path, encoding="utf-8") as fh:
            manifest = json.load(fh)
        audio = manifest.get("audio")
        self.assertIsNotNone(audio, "manifest TB harus punya blok audio")
        assert_testaments(self, audio, "tb")


if __name__ == "__main__":
    unittest.main()
