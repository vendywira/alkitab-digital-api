import json
import os
import tempfile
import unittest
from unittest import mock

import app as server

MANIFEST = {
    "translation": {
        "id": "tb",
        "name": "Terjemahan Baru",
        "abbreviation": "TB",
        "language": "id",
    },
    "content": {"version": 4},
    "audio": {"id": "tbsuara"},
    "audio_packages": [],
}

AYT = {
    "translation": {
        "id": "ayt",
        "name": "Alkitab Yang Terbuka",
        "abbreviation": "AYT",
        "language": "id",
    },
    "content": {"version": 1},
    "audio": {"id": "ayt_ai"},
    "audio_packages": [],
}


class CatalogueTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.manifest_path = os.path.join(self.tmp.name, "manifest.json")
        self.translations_path = os.path.join(self.tmp.name, "translations.json")
        with open(self.manifest_path, "w", encoding="utf-8") as fh:
            json.dump(MANIFEST, fh)
        with open(self.translations_path, "w", encoding="utf-8") as fh:
            json.dump({"translations": [AYT, MANIFEST]}, fh)
        for name, value in (
            ("MANIFEST_PATH", self.manifest_path),
            ("TRANSLATIONS_PATH", self.translations_path),
        ):
            patcher = mock.patch.object(server, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = server.app.test_client()

    def test_translations_dedupe_and_default_first(self):
        res = self.client.get("/api/translations")
        self.assertEqual(res.status_code, 200)
        ids = [item["translation"]["id"] for item in res.get_json()["translations"]]
        self.assertEqual(ids, ["tb", "ayt"])

    def test_manifest_by_id(self):
        res = self.client.get("/api/manifest?id=ayt")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["translation"]["id"], "ayt")
        self.assertEqual(self.client.get("/api/manifest?id=nope").status_code, 404)

    def test_health_counts_catalogue(self):
        res = self.client.get("/api/health")
        self.assertEqual(res.get_json()["translations"], 2)


if __name__ == "__main__":
    unittest.main()
