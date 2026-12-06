"""Tahap 1 (versi non-TB): alkitab.mobi -> data/versions/<id>/<kitab>.json.

Halaman pasal alkitab.mobi memuat perikop (`span.paragraphtitle`) dan ayat
(`span.reftext` + `<a name=vN>`), jadi teks + judul perikop diambil sekaligus.
Hasilnya dipakai `build_content.py --translation <id>`.

    python scrape_version.py ayt bis tl

HTML mentah di-cache di `data/sabda_versions/` supaya pengulangan tidak
mengunduh ulang. Hapus folder itu untuk mengambil versi terbaru dari sumber.
"""
from __future__ import annotations

import argparse
import html as html_module
import json
import os
import re
import ssl
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import books
import textclean
import versions

try:
    import certifi

    _SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except ImportError:  # server dengan CA bundle sistem
    _SSL_CONTEXT = ssl.create_default_context()

ROOT = os.path.dirname(os.path.abspath(__file__))
CACHE_ROOT = os.path.join(ROOT, "data", "sabda_versions")
OUT_ROOT = os.path.join(ROOT, "data", "versions")
BASE_URL = "https://alkitab.mobi/{version}/{code}/{chapter}/"
USER_AGENT = "Mozilla/5.0 (compatible; alkitab-pwa)"
WORKERS = int(os.environ.get("SCRAPE_WORKERS", "8"))
ATTEMPTS = 3

_P_RE = re.compile(r"<p\b[^>]*>(.*?)</p>", re.S)
_TITLE_RE = re.compile(
    r'class="paragraphtitle"[^>]*>(.*?)</span>', re.S
)
_TITLE_SPAN_RE = re.compile(
    r'<span[^>]*class="paragraphtitle"[^>]*>.*?</span>', re.S
)
_VERSE_RE = re.compile(
    r'class="reftext"[^>]*>\s*<a\s+name=v(\d+)\b[^>]*>\d+</a>\s*</span>', re.S
)
_RANGE_RE = re.compile(r'name=v(\d+)-(\d+)\b')
_MERGED_RE = re.compile(r"^\((\d+)-(\d+)\)")
_TAG_RE = re.compile(r"<[^>]+>")
_BR_RE = re.compile(r"<br\s*/?>", re.I)
_SPACE_RE = re.compile(r"[ \t\r\f\v]+")


class ScrapeError(Exception):
    pass


def _text(fragment: str) -> str:
    # Catatan sumber berformat <<[ ... ]>> / <[ ... ]> diambil isinya; kalau
    # tidak, _TAG_RE memakannya dan menyisakan ">" (mis. judul mazmur KJV).
    fragment = textclean.notes_to_text(fragment)
    fragment = _BR_RE.sub(" ", fragment)
    fragment = _TAG_RE.sub("", fragment)
    text = html_module.unescape(fragment)
    text = textclean.notes_to_text(text)
    return _SPACE_RE.sub(" ", text).strip()


def parse_chapter(html: str, omitted: list[int] | None = None, version: str = ""):
    """Ambil (ayat, perikop) dari satu halaman pasal alkitab.mobi.

    Nomor ayat tanpa teks (ayat yang memang tidak ada di versi itu, mis.
    1Sam 13:1 pada GNB) dilewati dan dicatat ke `omitted`. Judul perikop yang
    menempel pada ayat tersebut menunggu ayat berikutnya.
    """
    verses = []
    pericopes = []
    seen = set()
    pending_title = None
    for block in _P_RE.findall(html):
        title = _TITLE_RE.search(block)
        if title:
            pending_title = textclean.clean_text(version, _text(title.group(1)))
            # Judul bisa berada di paragraf yang sama dengan ayat pertama;
            # buang span judul agar tidak ikut menjadi teks ayat.
            block = _TITLE_SPAN_RE.sub(" ", block)
            if not _VERSE_RE.search(block):
                continue
        verse = _VERSE_RE.search(block)
        if not verse:
            continue
        number = int(verse.group(1))
        body = block[verse.end():]
        text = textclean.clean_text(version, _text(body))
        if textclean.is_placeholder(text):
            # Ayat hanya berisi penanda kosong dari sumber ([[EMPTY]], [KOSONG]).
            if omitted is not None:
                omitted.append(number)
            continue
        if number in seen:
            raise ScrapeError(f"ayat {number} muncul lebih dari sekali")
        if not text:
            # Ayat gabungan kadang hanya diberi teks di ayat pertama, mis.
            # 1Raj 22:52 berbunyi "(22-53) ..." dan ayat 53 dibiarkan kosong.
            merged = _MERGED_RE.match(verses[-1]["text"]) if verses else None
            if merged and int(merged.group(1)) <= number <= int(merged.group(2)):
                text = verses[-1]["text"]
            else:
                if omitted is not None:
                    omitted.append(number)
                continue
        seen.add(number)
        verses.append({"verse": number, "text": text})
        if pending_title:
            pericopes.append([number, pending_title])
            pending_title = None
    return verses, pericopes


def _fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30, context=_SSL_CONTEXT) as resp:
        return resp.read().decode("utf-8", "replace")


def fetch_chapter(version: str, book, chapter: int) -> str:
    cache_dir = os.path.join(CACHE_ROOT, version, book[3])
    cache_path = os.path.join(cache_dir, f"{chapter}.html")
    if os.path.isfile(cache_path):
        with open(cache_path, encoding="utf-8") as fh:
            return fh.read()

    url = BASE_URL.format(version=version, code=books.MOBI_CODES[book[0] - 1], chapter=chapter)
    last_error = None
    for attempt in range(1, ATTEMPTS + 1):
        try:
            body = _fetch(url)
            os.makedirs(cache_dir, exist_ok=True)
            with open(cache_path, "w", encoding="utf-8") as fh:
                fh.write(body)
            return body
        except Exception as exc:  # jaringan / 4xx / 5xx
            last_error = exc
            if attempt < ATTEMPTS:
                time.sleep(attempt)
    raise ScrapeError(f"{book[1]} {chapter}: {last_error}")


def _load_chapter(version: str, book, chapter: int):
    try:
        html = fetch_chapter(version, book, chapter)
        if _RANGE_RE.search(html):
            raise ScrapeError("ayat gabungan (vN-M)")
        omitted = []
        verses, pericopes = parse_chapter(html, omitted, version)
        if not verses:
            raise ScrapeError("tidak ada ayat")
        return chapter, verses, pericopes, omitted
    except ScrapeError as exc:
        raise ScrapeError(f"{version} {book[1]} {chapter}: {exc}") from exc


def scrape_book(version: str, book) -> tuple[str, int, int]:
    order, name, _testament, filename, chapter_count = book
    chapters = {}
    pericopes = {}
    absent = {}
    total = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = list(
            pool.map(
                lambda chapter: _load_chapter(version, book, chapter),
                range(1, chapter_count + 1),
            )
        )
    for chapter, verses, chapter_pericopes, omitted in sorted(results):
        chapters[str(chapter)] = verses
        pericopes[str(chapter)] = chapter_pericopes
        total += len(verses)
        if omitted:
            absent[str(chapter)] = omitted

    payload = {
        "book": filename,
        "chapters": chapters,
        "pericopes": pericopes,
    }
    if absent:
        payload["absent"] = absent
        flat = [f"{chapter}:{v}" for chapter, vs in absent.items() for v in vs]
        print(f"  {name}: ayat tidak ada di sumber: {', '.join(flat)}")
    out_dir = os.path.join(OUT_ROOT, version)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, filename + ".json"), "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
    return name, chapter_count, total


def scrape_version(version: str) -> None:
    grand_total = 0
    for book in books.BOOKS:
        name, chapter_count, total = scrape_book(version, book)
        grand_total += total
        print(f"  {name:18s} {chapter_count:3d} pasal  {total:5d} ayat")
    print(f"{version}: {grand_total} ayat -> data/versions/{version}/")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "versions",
        nargs="*",
        default=list(versions.VERSIONS),
        help="id terjemahan (mis. ayt bis tl); default semua",
    )
    args = ap.parse_args()
    known = set(versions.VERSIONS) | {versions.DEFAULT_TRANSLATION_ID}
    unknown = [v for v in args.versions if v not in known]
    if unknown:
        sys.exit(f"GAGAL: versi tidak dikenal: {', '.join(unknown)}")
    for version in args.versions:
        print(f"== {version}")
        try:
            scrape_version(version)
        except ScrapeError as exc:
            sys.exit(f"GAGAL {version}: {exc}")


if __name__ == "__main__":
    main()
