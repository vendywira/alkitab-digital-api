"""Tahap 2 (multi-terjemahan): data/versions/<id> -> DB + ZIP + katalog.

    python scrape_version.py ayt bis tl
    python build_content.py --translation ayt bis tl --version 1

Menulis, untuk tiap terjemahan:

  data/output/alkitab_<id>_content.db      (perantara)
  data/output/alkitab_<id>_v<N>.zip        (disajikan /api/download)
  data/output/translations.json            (katalog /api/translations)

`manifest.json` (terjemahan default TB) tidak diubah oleh skrip ini.

Kontrak: alkitab-pwa/docs/backend.md §4-§7. Jalankan manual, bukan via HTTP.
"""
from __future__ import annotations

import argparse
import re
import datetime
import hashlib
import json
import os
import sqlite3
import sys
import zipfile

import books
import textclean
import versions

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC_ROOT = os.path.join(ROOT, "data", "versions")
OUT = os.path.join(ROOT, "data", "output")
SCHEMA = os.path.join(ROOT, "schema_content.sql")
MANIFEST_PATH = os.path.join(OUT, "manifest.json")
TRANSLATIONS_PATH = os.path.join(OUT, "translations.json")
DB_SCHEMA_VERSION = 3
DB_NAME = "alkitab_content.db"


def verse_id(book_order: int, chapter: int, verse: int) -> int:
    return book_order * 1_000_000 + chapter * 1_000 + verse


def read_json(path: str):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: str, payload) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def load_book(version: str, book):
    """Validasi satu kitab hasil scrape terhadap books.py."""
    order, name, _testament, filename, chapter_count = book
    path = os.path.join(SRC_ROOT, version, filename + ".json")
    if not os.path.isfile(path):
        sys.exit(f"GAGAL {version}: {path} belum ada, jalankan scrape_version.py dulu.")
    data = read_json(path)
    chapters = data.get("chapters") or {}
    if len(chapters) != chapter_count:
        sys.exit(
            f"GAGAL {version} {name}: {len(chapters)} pasal, books.py bilang {chapter_count}"
        )
    for chapter in range(1, chapter_count + 1):
        if not chapters.get(str(chapter)):
            sys.exit(f"GAGAL {version} {name} {chapter}: pasal kosong")
    return data["chapters"], data.get("pericopes") or {}


def clean_pericope(title: str) -> str:
    """Bersihkan artefak judul dari sumber SABDA.

    Contoh: "Kapa’puasan ( ; )" (TORAJA), "Nabi !!- penjaga" (KSKK),
    dan placeholder "Sambatni" (SIMALUNGUN).
    """
    text = title.replace("\\(", "(").replace("\\)", ")")
    # Hapus placeholder SIMALUNGUN dan varian-nya
    text = re.sub(r"\s*\(Sambatni\)\s*", "", text, flags=re.I)
    text = re.sub(r"\bSambatni\b", "", text, flags=re.I)
    text = re.sub(r"\s*!!-+\s*", " — ", text)
    text = re.sub(r"\s*!!\s*\.*\s*$", "", text)
    text = re.sub(r"\s*\(\s*;\s*\)\s*$", "", text)
    return re.sub(r"\s+", " ", text).strip()


def pericope_of(chapters, pericopes, name, book_filename=None):
    """{(pasal, ayat): judul}; ayat sebelum judul pertama mewarisi judul sebelumnya.

    carry di-reset setiap kali buku berubah (dasarkan filename file sumber).
    """
    out = {}
    carry = None
    last_book = book_filename
    for chapter in sorted(chapters, key=int):
        ch = int(chapter)
        verses = sorted(rec["verse"] for rec in chapters[chapter])
        marks = {}
        for item in pericopes.get(str(ch), []):
            verse, title = int(item[0]), clean_pericope(item[1] or "")
            if not title:
                sys.exit(f"GAGAL {name} {ch}:{verse}: judul perikop kosong")
            if verse not in verses:
                sys.exit(f"GAGAL {name} {ch}:{verse}: judul perikop di ayat yang tidak ada")
            marks[verse] = title
        for verse in verses:
            # Reset carry when book changes (filename differs)
            if book_filename != last_book:
                carry = None
            last_book = book_filename
            carry = marks.get(verse, carry)
            out[(ch, verse)] = carry
    return out


def metadata_of(version: str) -> dict:
    """Metadata katalog; TB (default) memakai manifest.json + blok audio-nya."""
    if version != versions.DEFAULT_TRANSLATION_ID:
        return versions.VERSIONS[version]
    manifest = read_json(MANIFEST_PATH)
    meta = dict(manifest.get("translation") or {})
    if manifest.get("audio"):
        meta["audio"] = manifest["audio"]
    return meta


def build_translation(version: str, number: int, force: bool) -> dict:
    meta = metadata_of(version)
    is_default = version == versions.DEFAULT_TRANSLATION_ID
    source_dir = os.path.join(SRC_ROOT, version)
    if not os.path.isdir(source_dir):
        sys.exit(f"GAGAL: {source_dir} belum ada. Jalankan scrape_version.py dulu.")

    previous = 0
    if is_default and os.path.exists(MANIFEST_PATH):
        previous = read_json(MANIFEST_PATH).get("content", {}).get("version") or 0
    elif os.path.exists(TRANSLATIONS_PATH):
        for item in read_json(TRANSLATIONS_PATH).get("translations", []):
            if _id_of(item) == version:
                previous = (item.get("content") or {}).get("version") or 0
    if not force and number <= previous:
        sys.exit(
            f"GAGAL {version}: version {number} <= katalog lama ({previous}). "
            "Pakai --force kalau memang mau."
        )

    os.makedirs(OUT, exist_ok=True)
    db_path = os.path.join(OUT, f"alkitab_{version}_content.db")
    if os.path.exists(db_path):
        os.remove(db_path)

    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()
    db = sqlite3.connect(db_path)
    db.executescript(read_text(SCHEMA))
    db.execute(f"PRAGMA user_version = {DB_SCHEMA_VERSION}")
    db.execute(
        "INSERT INTO translations VALUES (?,?,?,?,?,?)",
        (
            version,
            meta["name"],
            meta["abbreviation"],
            meta.get("language", "id"),
            number,
            now,
        ),
    )

    total = 0
    for book in books.BOOKS:
        order, name, testament, _filename, chapter_count = book
        chapters, pericopes = load_book(version, book)
        if meta.get("inline_pericopes"):
            # TOBA: ringkasan pasal "I. … 1-4. II. …" + penanda "(I.)" di ayat.
            chapters, pericopes = textclean.expand_inline_pericopes(
                chapters, pericopes
            )
        if meta.get("skip_pericopes"):
            pericopes = {}
        pericope = pericope_of(chapters, pericopes, name, _filename)
        db.execute(
            "INSERT INTO books VALUES (?,?,?,?,?)",
            (order, name, testament, order, chapter_count),
        )
        rows = []
        for chapter in sorted(chapters, key=int):
            ch = int(chapter)
            for rec in chapters[chapter]:
                verse = int(rec["verse"])
                text = textclean.clean_text(version, (rec.get("text") or "").strip())
                if meta.get("skip_pericopes"):
                    # Judul perikop kadang menempel di teks ayat; perikop versi
                    # ini memang dimatikan, jadi fragmen judulnya dibuang.
                    text = textclean.strip_inline_pericope(text)
                if textclean.is_placeholder(text):
                    # Ayat penanda kosong dari sumber tidak perlu disajikan.
                    continue
                if not text:
                    sys.exit(f"GAGAL {version} {name} {ch}:{verse}: teks kosong")
                rows.append(
                    (
                        verse_id(order, ch, verse),
                        order,
                        ch,
                        verse,
                        text,
                        pericope[(ch, verse)],
                    )
                )
        db.executemany("INSERT INTO verses VALUES (?,?,?,?,?,?)", rows)
        total += len(rows)
        print(f"  {name:18s} {chapter_count:3d} pasal  {len(rows):5d} ayat  (kumulatif {total})")

    db.execute(
        "INSERT INTO verses_fts(rowid, text, pericope) "
        "SELECT id, text, COALESCE(pericope, '') FROM verses"
    )
    db.commit()
    integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
    duplicate = db.execute(
        "SELECT COUNT(*) FROM (SELECT book_id, chapter, verse FROM verses "
        "GROUP BY 1,2,3 HAVING COUNT(*) > 1)"
    ).fetchone()[0]
    stored = db.execute("SELECT COUNT(*) FROM verses").fetchone()[0]
    db.close()
    if integrity != "ok":
        sys.exit(f"GAGAL {version}: integrity_check = {integrity}")
    if duplicate:
        sys.exit(f"GAGAL {version}: {duplicate} (book, chapter, verse) duplikat")
    if stored != total:
        sys.exit(f"GAGAL {version}: {stored} ayat tersimpan, seharusnya {total}")
    print(f"  {version}: {total} ayat, integrity ok")

    zip_name = f"alkitab_{version}_v{number}.zip"
    zip_path = os.path.join(OUT, zip_name)
    for stale in os.listdir(OUT):
        if stale.startswith(f"alkitab_{version}_v") and stale.endswith(".zip") and stale != zip_name:
            os.remove(os.path.join(OUT, stale))
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.write(db_path, DB_NAME)

    size = os.path.getsize(zip_path)
    digest = hashlib.sha256()
    with open(zip_path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)

    entry = {
        "translation": {
            "id": version,
            "name": meta["name"],
            "abbreviation": meta["abbreviation"],
            "language": meta.get("language", "id"),
        },
        "content": {
            "version": number,
            "last_updated": now,
            "zip_url": f"/api/download/{zip_name}",
            "zip_size": size,
            "zip_checksum": "sha256:" + digest.hexdigest(),
            "db_filename": DB_NAME,
            "db_schema_version": DB_SCHEMA_VERSION,
        },
        "audio_packages": [],
    }
    if meta.get("audio"):
        entry["audio"] = dict(meta["audio"])
    print(f"  zip {zip_name}  {size} byte  sha256:{digest.hexdigest()}")
    return entry


def read_text(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def _id_of(entry: dict) -> str:
    return str((entry.get("translation") or {}).get("id", "")).strip().lower()


def refresh_entry(version: str) -> dict:
    """Pakai entri katalog yang ada, perbarui metadata/audio dari versions.py.

    Dipakai `--catalogue-only`: teks dan ZIP tidak dibangun ulang.
    """
    meta = metadata_of(version)
    entry = None
    if os.path.exists(TRANSLATIONS_PATH):
        for item in read_json(TRANSLATIONS_PATH).get("translations", []):
            if _id_of(item) == version:
                entry = item
                break
    if entry is None:
        sys.exit(f"GAGAL {version}: belum ada di translations.json, build dulu.")
    entry["translation"] = {
        "id": version,
        "name": meta["name"],
        "abbreviation": meta["abbreviation"],
        "language": meta.get("language", "id"),
    }
    if meta.get("audio"):
        entry["audio"] = dict(meta["audio"])
    else:
        entry.pop("audio", None)
    return entry


def update_catalogue(new_entries: list[dict]) -> None:
    """Gabungkan entri baru ke translations.json, default TB tetap di depan."""
    existing = []
    if os.path.exists(TRANSLATIONS_PATH):
        payload = read_json(TRANSLATIONS_PATH)
        if isinstance(payload, dict):
            payload = payload.get("translations") or []
        existing = [item for item in payload if isinstance(item, dict)]

    if os.path.exists(MANIFEST_PATH):
        default = read_json(MANIFEST_PATH)
        existing = [item for item in existing if _id_of(item) != _id_of(default)]

    by_id = {}
    for item in existing:
        by_id[_id_of(item)] = item
    if os.path.exists(MANIFEST_PATH):
        default = read_json(MANIFEST_PATH)
        by_id[_id_of(default)] = default
    for item in new_entries:
        by_id[_id_of(item)] = item

    order = [versions.DEFAULT_TRANSLATION_ID, *versions.VERSIONS.keys()]
    ordered = [by_id.pop(key) for key in order if key in by_id]
    ordered.extend(by_id.values())
    write_json(TRANSLATIONS_PATH, {"translations": ordered})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--translation",
        nargs="+",
        default=list(versions.VERSIONS),
        help="id terjemahan yang dibangun (default semua)",
    )
    ap.add_argument("--version", type=int, help="nomor versi paket (wajib saat build)")
    ap.add_argument(
        "--force",
        action="store_true",
        help="izinkan versi sama/lebih kecil dari katalog lama",
    )
    ap.add_argument(
        "--catalogue-only",
        action="store_true",
        help="hanya segarkan metadata/audio di katalog, tanpa build ZIP",
    )
    args = ap.parse_args()

    known = set(versions.VERSIONS) | {versions.DEFAULT_TRANSLATION_ID}
    unknown = [v for v in args.translation if v not in known]
    if unknown:
        sys.exit(f"GAGAL: versi tidak dikenal: {', '.join(unknown)}")

    if args.catalogue_only:
        entries = [refresh_entry(v) for v in args.translation]
        update_catalogue(entries)
        print(f"katalog data/output/translations.json ({len(entries)} entri disegarkan)")
        return

    if args.version is None:
        sys.exit("GAGAL: --version wajib untuk build paket.")

    entries = []
    for version in args.translation:
        print(f"== {version}")
        entry = build_translation(version, args.version, args.force)
        if version == versions.DEFAULT_TRANSLATION_ID:
            write_json(MANIFEST_PATH, entry)
            print("manifest data/output/manifest.json diperbarui (terjemahan default)")
        else:
            entries.append(entry)
    # Selalu tulis ulang katalog supaya entri default ikut versi manifest terbaru.
    update_catalogue(entries)
    print(f"katalog data/output/translations.json ({len(entries)} entri diperbarui)")


if __name__ == "__main__":
    main()
