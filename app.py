"""Flask app: katalog terjemahan + manifest + download ZIP + health.

Kontrak: alkitab-pwa/docs/backend.md §4.
"""
import json
import os
import re
import ssl
import urllib.request

try:
    import certifi

    _SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except ImportError:  # server dengan CA bundle sistem
    _SSL_CONTEXT = ssl.create_default_context()

from flask import Flask, abort, jsonify, request, send_from_directory

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(BASE_DIR, "data", "output")
MANIFEST_PATH = os.path.join(OUTPUT_DIR, "manifest.json")
TRANSLATIONS_PATH = os.path.join(OUTPUT_DIR, "translations.json")
CACHE_DIR = os.path.join(BASE_DIR, "data", "cache", "audio_timings")
KARAOKE_URL = "https://karaoke.sabda.org/chapter.php"

# Hanya versi ini yang punya mp3 kualitas `mobile/`; versi lain (mis. ayt_ai)
# hanya tersedia di `cd/`, jadi URL sumber dibiarkan apa adanya.
MOBILE_AUDIO_VERSIONS = {
    "tbsuara", "kjv", "bis", "bali", "madura", "makasar",
    "toraja", "karo", "simalungun", "sb2010", "jawa1981",
}

# Urutan kanonik 1-66 -> kode book karaoke SABDA.
BOOK_CODES = [
    "Kej", "Kel", "Ima", "Bil", "Ula", "Yos", "Hak", "Rut", "1Sa", "2Sa",
    "1Ra", "2Ra", "1Ta", "2Ta", "Ezr", "Neh", "Est", "Ayb", "Mzm", "Ams",
    "Pkh", "Kid", "Yes", "Yer", "Rat", "Yeh", "Dan", "Hos", "Yoe", "Amo",
    "Oba", "Yun", "Mik", "Nah", "Hab", "Zef", "Hag", "Zak", "Mal", "Mat",
    "Mrk", "Luk", "Yoh", "Kis", "Rom", "1Ko", "2Ko", "Gal", "Efe", "Flp",
    "Kol", "1Te", "2Te", "1Ti", "2Ti", "Tit", "Flm", "Ibr", "Yak", "1Pt",
    "2Pt", "1Yo", "2Yo", "3Yo", "Yud", "Why",
]

_SPAN_RE = re.compile(r"<span\b([^>]*)>(.*?)</span>", re.S)
_BEGIN_RE = re.compile(r'data-begin="([0-9.]+)"')
_DUR_RE = re.compile(r'data-dur="([0-9.]+)"')
_SUP_RE = re.compile(r"<sup[^>]*>(\d+)</sup>")
_SOURCE_RE = re.compile(r'<source[^>]*src="([^"]+)"')

app = Flask(__name__)


def _read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def parse_audio_page(html, version=""):
    """Ambil URL audio dan timing per ayat dari halaman karaoke."""
    match = _SOURCE_RE.search(html)
    source = match.group(1) if match else ""
    if source and version in MOBILE_AUDIO_VERSIONS:
        source = source.replace("/mp3/cd/", "/mp3/mobile/")
    verses = []
    for attrs, body in _SPAN_RE.findall(html):
        begin = _BEGIN_RE.search(attrs)
        dur = _DUR_RE.search(attrs)
        verse = _SUP_RE.search(body)
        if not (begin and dur and verse):
            continue
        start = float(begin.group(1))
        verses.append(
            {
                "verse": int(verse.group(1)),
                "begin": start,
                "end": round(start + float(dur.group(1)), 2),
            }
        )
    return source, verses


def fetch_audio_page(url):
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 (compatible; alkitab-audio)"}
    )
    with urllib.request.urlopen(req, timeout=20, context=_SSL_CONTEXT) as resp:
        return resp.read().decode("utf-8", "replace")


def _translation_id(entry):
    translation = entry.get("translation") or {}
    return str(translation.get("id", "")).strip().lower()


def _catalogue():
    """Daftar terjemahan: `translations.json` (opsional) + manifest default.

    `translations.json` berisi list entri berskema sama dengan `/api/manifest`.
    Manifest default selalu ikut supaya katalog tidak pernah kosong selama
    paket utama tersedia.
    """
    items = []
    if os.path.exists(TRANSLATIONS_PATH):
        payload = _read_json(TRANSLATIONS_PATH)
        if isinstance(payload, dict):
            payload = payload.get("translations") or []
        items = [item for item in payload if isinstance(item, dict)]

    if os.path.exists(MANIFEST_PATH):
        default = _read_json(MANIFEST_PATH)
        default_id = _translation_id(default)
        if default_id:
            # Default selalu di depan, termasuk bila translations.json juga
            # memuat entri yang sama.
            items = [
                item for item in items if _translation_id(item) != default_id
            ]
            items.insert(0, default)
    return items


@app.route("/api/translations", methods=["GET"])
def get_translations():
    items = _catalogue()
    if not items:
        abort(503, description="Belum ada terjemahan yang tersedia.")
    return jsonify({"translations": items})


@app.route("/api/manifest", methods=["GET"])
def get_manifest():
    translation_id = str(request.args.get("id", "")).strip().lower()
    if translation_id:
        for item in _catalogue():
            if _translation_id(item) == translation_id:
                return jsonify(item)
        abort(404, description="Terjemahan tidak tersedia.")

    if not os.path.exists(MANIFEST_PATH):
        abort(503, description="Manifest belum tersedia.")
    return jsonify(_read_json(MANIFEST_PATH))


@app.route("/api/audio/timings", methods=["GET"])
def audio_timings():
    version = str(request.args.get("version", "")).strip()
    if not re.fullmatch(r"[a-z0-9_]{1,32}", version):
        abort(400, description="Versi audio tidak valid.")
    try:
        book = int(request.args.get("book", ""))
        chapter = int(request.args.get("chapter", ""))
    except (TypeError, ValueError):
        abort(400, description="Nomor kitab/pasal tidak valid.")
    if not 1 <= book <= 66 or chapter < 1:
        abort(400, description="Nomor kitab/pasal di luar jangkauan.")

    cache_path = os.path.join(CACHE_DIR, f"{version}_{book}_{chapter}.json")
    if os.path.isfile(cache_path):
        return jsonify(_read_json(cache_path))

    url = (
        f"{KARAOKE_URL}?book={BOOK_CODES[book - 1]}"
        f"&chapter={chapter}&version={version}"
    )
    try:
        html = fetch_audio_page(url)
    except Exception:
        abort(502, description="Halaman audio tidak bisa diambil.")

    audio_url, verses = parse_audio_page(html, version)
    # Sebagian versi punya audio tetapi tanpa data-begin per ayat. Audio tetap
    # bisa diputar; timing kosong berarti sorotan per ayat tidak tersedia.
    if not verses and not audio_url:
        abort(502, description="Timing audio tidak ditemukan.")

    payload = {
        "version": version,
        "book": book,
        "chapter": chapter,
        "audio_url": audio_url,
        "verses": verses,
    }
    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(payload, f)
    return jsonify(payload)


@app.route("/api/download/<filename>", methods=["GET"])
def download_zip(filename):
    if not filename.endswith(".zip"):
        abort(400, description="Hanya file ZIP yang diizinkan.")
    if ".." in filename or "/" in filename or "\\" in filename:
        abort(400, description="Nama file tidak valid.")
    if not os.path.isfile(os.path.join(OUTPUT_DIR, filename)):
        abort(404, description="File tidak ditemukan.")
    return send_from_directory(OUTPUT_DIR, filename, as_attachment=True)


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify(
        {
            "status": "ok",
            "manifest_exists": os.path.exists(MANIFEST_PATH),
            "translations": len(_catalogue()),
        }
    )


@app.after_request
def cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Methods"] = "GET, OPTIONS"
    return resp


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8888, debug=True)
