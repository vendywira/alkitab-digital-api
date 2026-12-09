"""Flask app: katalog terjemahan + manifest + download ZIP + health.

Kontrak: alkitab-pwa/docs/backend.md §4.
"""
import hashlib
import json
import os
import re
import ssl
import time
import urllib.request
from html.parser import HTMLParser

try:
    import certifi

    _SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except ImportError:  # server dengan CA bundle sistem
    _SSL_CONTEXT = ssl.create_default_context()

from flask import Flask, abort, jsonify, request, send_from_directory

import books
import versions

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


# --- Bagikan ayat: sumber SABDA, tanpa database -----------------------------
#
# Teks ayat diambil on-demand dari MCP resmi SABDA (JSON-RPC di atas HTTP).
# Backend tidak menyimpan Alkitab; yang disimpan hanya cache kecil di memori
# supaya crawler media sosial yang menembak URL yang sama tidak membanjiri
# SABDA.

SABDA_MCP_URL = "https://mcp.sabda.org/alkitab/"
SHARE_CACHE_TTL = 6 * 3600
SHARE_CACHE_MAX = 1000
_share_cache = {}

_TRANSLATION_RE = re.compile(r"[a-z0-9_]{1,16}")


def _sabda_rpc(method, params):
    body = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    ).encode("utf-8")
    req = urllib.request.Request(
        SABDA_MCP_URL,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": "Mozilla/5.0 (compatible; alkitab-share)",
        },
    )
    with urllib.request.urlopen(req, timeout=10, context=_SSL_CONTEXT) as resp:
        raw = resp.read().decode("utf-8", "replace")
        content_type = resp.headers.get("Content-Type", "")
    # Server boleh memilih SSE; ambil event `data:` terakhir.
    if "text/event-stream" in content_type:
        lines = [ln[5:].strip() for ln in raw.splitlines() if ln.startswith("data:")]
        raw = lines[-1] if lines else "{}"
    return json.loads(raw)


def _sabda_verse(book_order, chapter, verse, translation):
    """Teks satu ayat dari SABDA. LookupError = ayat/terjemahan tidak ada."""
    payload = _sabda_rpc(
        "tools/call",
        {
            "name": "get_bible_verse",
            "arguments": {
                "book": BOOK_CODES[book_order - 1],
                "chapter": chapter,
                "verse": verse,
                "translation": translation,
            },
        },
    )
    result = payload.get("result") or {}
    data = result.get("structuredContent") or {}
    # SABDA diam-diam mengembalikan ayat 1 kalau nomor ayat di luar batas pasal.
    raw = data.get("raw") or {}
    try:
        clamped = (
            int(raw.get("chapter", chapter)) != chapter
            or int(raw.get("verse", verse)) != verse
        )
    except (TypeError, ValueError):
        clamped = False
    if clamped:
        raise LookupError("Ayat tidak ditemukan.")
    if result.get("isError") or not str(data.get("text") or "").strip():
        message = ""
        for item in result.get("content") or []:
            message = str(item.get("text") or "")
            break
        raise LookupError(message or "Ayat tidak ditemukan di SABDA.")
    return data


def _translation_meta(translation):
    """Metadata terjemahan; TB tidak ada di VERSIONS (default manifest)."""
    meta = versions.VERSIONS.get(translation)
    if meta:
        return meta
    for item in _catalogue():
        if _translation_id(item) == translation:
            return item.get("translation") or None
    return None


def _verse_payload(translation, book_order, chapter, verse):
    """Validasi + ambil ayat (dengan cache). ValueError = input salah."""
    meta = _translation_meta(translation)
    if meta is None:
        raise ValueError("Terjemahan tidak dikenal.")
    if not 1 <= book_order <= len(books.BOOKS):
        raise ValueError("Nomor kitab di luar jangkauan.")
    _, book_name, _, _, chapters = books.BOOKS[book_order - 1]
    if not 1 <= chapter <= chapters:
        raise ValueError("Nomor pasal di luar jangkauan.")
    if verse < 1:
        raise ValueError("Nomor ayat tidak valid.")

    key = (translation, book_order, chapter, verse)
    now = time.time()
    hit = _share_cache.get(key)
    if hit and now - hit[0] < SHARE_CACHE_TTL:
        return hit[1]

    data = _sabda_verse(book_order, chapter, verse, translation)
    raw = data.get("raw") or {}
    bible = (raw.get("bible") or {}).get(translation) or {}
    copyright_text = ((bible.get("copyright") or {}).get("text") or "").strip()
    payload = {
        "translation": {
            "id": translation,
            "name": meta["name"],
            "abbreviation": meta["abbreviation"],
            "language": meta["language"],
        },
        "book": {
            "order": book_order,
            "name": book_name,
            "slug": book_slug(book_order),
            "abbr": (raw.get("abbr") or "").strip(),
        },
        "chapter": chapter,
        "verse": verse,
        "reference": data.get("reference") or f"{book_name} {chapter}:{verse}",
        "text": str(data["text"]).strip(),
        "copyright": copyright_text or "SABDAweb",
        "source": "https://alkitab.sabda.org",
    }
    if len(_share_cache) >= SHARE_CACHE_MAX:
        _share_cache.clear()
    _share_cache[key] = (now, payload)
    return payload


def _verse_range_payload(translation, book_order, chapter, verse, verse_end):
    """Payload satu ayat atau rentang; rentang digabung menjadi satu kutipan."""
    payload = _verse_payload(translation, book_order, chapter, verse)
    if verse_end == verse:
        return payload
    texts = [str(payload["text"]).strip()]
    for number in range(verse + 1, verse_end + 1):
        item = _verse_payload(translation, book_order, chapter, number)
        texts.append(str(item["text"]).strip())
    merged = dict(payload)
    merged["verse_end"] = verse_end
    merged["reference"] = (
        f"{payload['book']['name']} {chapter}:{verse}\u2013{verse_end}"
    )
    merged["text"] = " ".join(texts)
    return merged


def _share_url(translation, book_order, chapter, verse, verse_end=None):
    span = f"{verse}-{verse_end}" if verse_end and verse_end != verse else verse
    return f"/{translation}/{book_slug(book_order)}/{chapter}/{span}"


# --- Tafsiran ayat: sumber SABDA, tanpa database ----------------------------

_commentary_cache = {}
COMMENTARY_CACHE_MAX = 200


class _CommentaryParser(HTMLParser):
    """HTML tafsiran SABDA -> blok terstruktur.

    Semua daftar di sumber memakai `<ul type="none">`, jadi item bukan butir:
    penomoran (I., (1), a.) sudah ada di teks dan indentasi menyimpan tingkat
    outline. Parser menyimpan keduanya: `type` (heading/teks) dan `depth`.
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks = []
        self._depth = 0
        self._current = None
        self._skip = 0

    def _flush(self):
        if self._current is None:
            return
        text = re.sub(r"\s+", " ", self._current["text"]).strip()
        # Sumber kadang kehilangan huruf penanda ("a.", "b.") dan menyisakan
        # ". " di awal; penomoran lain (I., (1), [1]) dibiarkan apa adanya.
        text = re.sub(r"^\.\s+", "", text)
        if text:
            self.blocks.append(
                {
                    "type": self._current["type"],
                    "text": text,
                    "depth": self._current["depth"],
                }
            )
        self._current = None

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        elif tag == "ul" or tag == "ol":
            self._flush()
            self._depth += 1
        elif tag == "li":
            self._flush()
            self._current = {
                "type": "text",
                "depth": max(0, self._depth - 1),
                "text": "",
            }
        elif tag == "h3":
            self._flush()
            self._current = {"type": "heading", "depth": 0, "text": ""}
        elif tag == "br":
            if self._current is not None:
                self._current["text"] += " "
        elif tag in ("p", "div", "blockquote"):
            self._flush()

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip = max(0, self._skip - 1)
        elif tag == "ul" or tag == "ol":
            self._flush()
            self._depth = max(0, self._depth - 1)
        elif tag in ("li", "h3", "p", "div", "blockquote"):
            self._flush()

    def handle_data(self, data):
        if self._skip:
            return
        if self._current is None:
            if not data.strip():
                return
            self._current = {
                "type": "text",
                "depth": max(0, self._depth - 1),
                "text": "",
            }
        self._current["text"] += data


def html_to_blocks(fragment):
    parser = _CommentaryParser()
    parser.feed(fragment)
    parser.close()
    parser._flush()
    return parser.blocks


def _commentary_blocks(book_order, chapter, verse):
    """Blok tafsiran satu ayat. LookupError = tidak ada tafsiran."""
    _, book_name, _, _, _ = books.BOOKS[book_order - 1]
    payload = _sabda_rpc(
        "tools/call",
        {
            "name": "get_commentary",
            "arguments": {"reference": f"{book_name} {chapter}:{verse}"},
        },
    )
    result = payload.get("result") or {}
    data = result.get("structuredContent") or {}
    notes = []
    for source in ((data.get("raw") or {}).get("text") or {}).get("results", {}).values():
        inner = (source.get("data") or {}).get("results") or {}
        for verse_id, item in inner.items():
            note = (
                ((item.get("res") or {}).get(verse_id) or {}).get("texts") or {}
            ).get("note") or ""
            if note.strip():
                notes.append(note)
    blocks = html_to_blocks("\n".join(notes))
    if not blocks:
        raise LookupError("Tafsiran tidak ditemukan.")
    return blocks


def _commentary_payload(book_order, chapter, verse):
    key = (book_order, chapter, verse)
    now = time.time()
    hit = _commentary_cache.get(key)
    if hit and now - hit[0] < SHARE_CACHE_TTL:
        return hit[1]
    blocks = _commentary_blocks(book_order, chapter, verse)
    _, book_name, _, _, _ = books.BOOKS[book_order - 1]
    payload = {
        "reference": f"{book_name} {chapter}:{verse}",
        "book": {
            "order": book_order,
            "name": book_name,
            "slug": book_slug(book_order),
        },
        "chapter": chapter,
        "verse": verse,
        "blocks": blocks,
        "source": "https://alkitab.sabda.org",
    }
    if len(_commentary_cache) >= COMMENTARY_CACHE_MAX:
        _commentary_cache.clear()
    _commentary_cache[key] = (now, payload)
    return payload


def _commentary_section_reference(book_name, chapter, start, end):
    span = f"{start}\u2013{end}" if end != start else f"{start}"
    return f"{book_name} {chapter}:{span}"


def _commentary_range_payload(book_order, chapter, verse, verse_end):
    """Tafsiran rentang, digabung per perikop.

    SABDA tidak mengirim catatan untuk referensi rentang, jadi tiap ayat diambil
    sendiri (cache per ayat dipakai ulang) lalu catatan yang identik digabung.
    Ayat tanpa tafsiran dilewati; gagal semua = LookupError.
    """
    key = ("range", book_order, chapter, verse, verse_end)
    now = time.time()
    hit = _commentary_cache.get(key)
    if hit and now - hit[0] < SHARE_CACHE_TTL:
        return hit[1]
    _, book_name, _, _, _ = books.BOOKS[book_order - 1]
    sections = []
    previous = None
    for number in range(verse, verse_end + 1):
        try:
            item = _commentary_payload(book_order, chapter, number)
        except LookupError:
            previous = None
            continue
        blocks = item["blocks"]
        if sections and previous == number - 1 and sections[-1]["blocks"] == blocks:
            sections[-1]["verse_end"] = number
            sections[-1]["reference"] = _commentary_section_reference(
                book_name, chapter, sections[-1]["verse"], number
            )
        else:
            sections.append(
                {
                    "reference": _commentary_section_reference(
                        book_name, chapter, number, number
                    ),
                    "verse": number,
                    "verse_end": number,
                    "blocks": blocks,
                }
            )
        previous = number
    if not sections:
        raise LookupError("Tafsiran tidak ditemukan.")
    payload = {
        "reference": _commentary_section_reference(
            book_name, chapter, verse, verse_end
        ),
        "book": {
            "order": book_order,
            "name": book_name,
            "slug": book_slug(book_order),
        },
        "chapter": chapter,
        "verse": verse,
        "verse_end": verse_end,
        "sections": sections,
        "source": "https://alkitab.sabda.org",
    }
    if len(_commentary_cache) >= COMMENTARY_CACHE_MAX:
        _commentary_cache.clear()
    _commentary_cache[key] = (now, payload)
    return payload


_SLUG_TO_ORDER = {code.lower(): i + 1 for i, code in enumerate(BOOK_CODES)}


def book_order(value):
    """Nomor kitab dari angka 1-66 atau slug (`yoh`, `mzm`, `1sa`)."""
    raw = str(value or "").strip()
    if raw.isdigit():
        return int(raw)
    return _SLUG_TO_ORDER.get(raw.lower(), 0)


def book_slug(book_order_value):
    return BOOK_CODES[book_order_value - 1].lower()


# Ayat tunggal (`16`) atau rentang (`16-18`), seperti di tautan berbagi.
_VERSE_ARG_RE = re.compile(r"^(\d{1,3})(?:-(\d{1,3}))?$")
MAX_SHARE_RANGE = 50


def _reference_args(ranges=False):
    """Query book/chapter/verse yang valid, atau abort 400.

    Kembalikan `(book, chapter, verse, verse_end)`; `verse_end` = `verse`
    untuk ayat tunggal. Rentang hanya diterima bila `ranges=True`.
    """
    book_order_value = book_order(request.args.get("book", ""))
    try:
        chapter = int(request.args.get("chapter", ""))
    except (TypeError, ValueError):
        abort(400, description="Nomor kitab/pasal/ayat tidak valid.")
    match = _VERSE_ARG_RE.fullmatch(str(request.args.get("verse", "")).strip())
    if match is None or (match.group(2) and not ranges):
        abort(400, description="Nomor kitab/pasal/ayat tidak valid.")
    verse = int(match.group(1))
    verse_end = int(match.group(2)) if match.group(2) else verse
    if not 1 <= book_order_value <= len(books.BOOKS):
        abort(400, description="Nomor kitab di luar jangkauan.")
    chapters = books.BOOKS[book_order_value - 1][4]
    if not 1 <= chapter <= chapters:
        abort(400, description="Nomor pasal di luar jangkauan.")
    if verse < 1 or verse_end < verse:
        abort(400, description="Nomor ayat tidak valid.")
    if verse_end - verse + 1 > MAX_SHARE_RANGE:
        abort(400, description="Rentang ayat terlalu panjang.")
    return book_order_value, chapter, verse, verse_end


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


# Halaman berbagi ada di situs PWA (statis) dan memanggil endpoint ini.
APP_URL = "https://alkitabdigital.my.id"

# Cache HTTP untuk crawler/berbagi; isinya juga di-cache di memori backend.
CACHE_SECONDS = SHARE_CACHE_TTL
RATE_LIMIT_PER_MINUTE = 120
_rate_hits = {}


def _json_cached(payload, max_age=CACHE_SECONDS):
    """JSON dengan ETag + Cache-Control, dan 304 untuk If-None-Match."""
    body = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    etag = hashlib.sha1(body.encode("utf-8")).hexdigest()
    incoming = request.headers.get("If-None-Match", "")
    if f'"{etag}"' in incoming or f'W/"{etag}"' in incoming:
        response = app.response_class(status=304)
    else:
        response = jsonify(payload)
    response.headers["Cache-Control"] = (
        f"public, max-age={max_age}, stale-while-revalidate=86400"
    )
    response.set_etag(etag)
    return response


def _rate_limited():
    """Batas sederhana per IP agar crawler tidak membanjiri SABDA."""
    if app.config.get("TESTING") or RATE_LIMIT_PER_MINUTE <= 0:
        return False
    forwarded = request.headers.get("X-Forwarded-For", "")
    ip = (forwarded.split(",")[0].strip() or request.remote_addr or "-")
    now = time.time()
    if len(_rate_hits) > 5000:
        _rate_hits.clear()
    hits = [t for t in _rate_hits.get(ip, []) if now - t < 60]
    if len(hits) >= RATE_LIMIT_PER_MINUTE:
        _rate_hits[ip] = hits
        return True
    hits.append(now)
    _rate_hits[ip] = hits
    return False

@app.route("/api/verse", methods=["GET"])
def get_verse():
    if _rate_limited():
        abort(429, description="Terlalu banyak permintaan. Coba lagi sebentar.")
    translation = str(request.args.get("translation", "tb")).strip().lower()
    if not _TRANSLATION_RE.fullmatch(translation):
        abort(400, description="Kode terjemahan tidak valid.")
    book_order_value, chapter, verse, verse_end = _reference_args(ranges=True)
    try:
        payload = _verse_range_payload(
            translation, book_order_value, chapter, verse, verse_end
        )
    except ValueError as e:
        abort(400, description=str(e))
    except LookupError as e:
        abort(404, description=str(e))
    except Exception:
        abort(502, description="SABDA tidak bisa dihubungi.")
    payload["share_url"] = APP_URL + _share_url(
        translation, book_order_value, chapter, verse, verse_end
    )
    return _json_cached(payload)

@app.route("/api/commentary", methods=["GET"])
def get_commentary():
    if _rate_limited():
        abort(429, description="Terlalu banyak permintaan. Coba lagi sebentar.")
    book_order, chapter, verse, verse_end = _reference_args(ranges=True)
    try:
        payload = (
            _commentary_payload(book_order, chapter, verse)
            if verse_end == verse
            else _commentary_range_payload(
                book_order, chapter, verse, verse_end
            )
        )
    except LookupError as e:
        abort(404, description=str(e))
    except Exception:
        abort(502, description="SABDA tidak bisa dihubungi.")
    return _json_cached(payload)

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
