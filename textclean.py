"""Bersihkan artefak teks dari sumber SABDA (alkitab.mobi).

Artefak yang ditangani:

  * ``<<[The first to Timothy ...]>>`` / ``<[A Psalm of David ...]>`` — catatan
    sumber yang memakai kurung siku di dalam `<...>`; kalau dibiarkan, parser
    tag menyisakan ``>`` di teks (KJV).
  * ``!!-`` / ``!!—`` — em dash yang ditulis sumber sebagai ``!!`` + strip
    (TOBA, KSKK, JAWA2).
  * mojibake ``Â`` (NBSP), ``â€™`` (’), ``ï¿½`` (é pada MSG).
  * ``!!(........)`` — sisa catatan ENDE.
  * en dash di tengah kata pada KJV (``us–ward``, ``joint–heirs``).
  * placeholder ayat yang isinya hanya penanda: ``[[EMPTY]]``, ``[KOSONG]``,
    ``[[OMITTED TEXT]]``.
"""
from __future__ import annotations

import re

# Catatan sumber: <<...>>, <<[ ... ]>>, <[ ... ]>  (diambil isinya)
INLINE_NOTE_RE = re.compile(r"<<(.*?)>>|<\[(.*?)\]>", re.S)


def _note_text(match: re.Match) -> str:
    inner = (match.group(1) if match.group(1) is not None else match.group(2)).strip()
    inner = re.sub(r"^\[(.*)\]$", r"\1", inner, flags=re.S)
    return inner


def notes_to_text(text: str) -> str:
    """Ubah catatan `<[...]>` / `<<...>>` menjadi teks biasa."""
    return INLINE_NOTE_RE.sub(_note_text, text)

# Ayat yang isinya cuma penanda kosong dari sumber
PLACEHOLDER_RE = re.compile(
    r"^\[{1,2}\s*(?:EMPTY|KOSONG|OMITTED(?:\s+TEXT)?)\s*\]{1,2}$", re.I
)

# "!!-", "!!—", "!! –" -> em dash
EMDASH_ARTIFACT_RE = re.compile(r"\s*!!\s*[-–—]\s*")

_MOJIBAKE = (
    ("\u00c2\u00a0", " "),   # Â + NBSP
    ("\u00c2 ", " "),        # Â + spasi
    ("\u00e2\u20ac\u2122", "’"),
    ("\u00e2\u20ac\u0153", "“"),
    ("\u00e2\u20ac\u009d", "”"),
    # 0x93 di cp1252 menjadi “ (U+201C) saat didekode
    ("\u00e2\u20ac\u201c", "–"),
    ("\u00e2\u20ac\u201d", "—"),
)


def clean_text(version: str, text: str) -> str:
    """Perbaiki artefak teks untuk satu ayat/judul. Aman dipanggil berulang."""
    if not text:
        return text
    text = notes_to_text(text)
    text = text.replace("\u00a0", " ")
    for broken, fixed in _MOJIBAKE:
        if broken in text:
            text = text.replace(broken, fixed)
    text = EMDASH_ARTIFACT_RE.sub(" — ", text)
    if version == "msg":
        # ï¿½ berasal dari byte cp1252 yang rusak. Dua pola kehilangan lebih
        # dari satu huruf, sisanya satu huruf (é).
        for probe in ("ï¿½", "\ufffd"):
            text = text.replace(f"s{probe}nces", "séances")
            text = text.replace(f"fianc{probe}", "fiancé")
            text = text.replace(probe, "é")
    if version == "ende":
        text = re.sub(r"\s*!!\(\s*\.+\s*\)", "", text)
    if version == "av":
        text = text.replace("––", "--")
        text = re.sub(r"(?<=\w)–(?=\w)", "-", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def is_placeholder(text: str) -> bool:
    """True kalau ayat hanya berisi penanda kosong dari sumber."""
    return bool(PLACEHOLDER_RE.match((text or "").strip()))


# Fragmen judul perikop yang menempel di dalam teks ayat, mis.
# "[Binatang na Mandarat hun Laut]" pada SIMALUNGUN Why 13:1.
INLINE_TITLE_RE = re.compile(r"\[([^\[\]]{1,60})\]")


def strip_inline_pericope(text: str) -> str:
    """Buang fragmen kurung siku tanpa tanda baca (judul perikop nyasar)."""
    def repl(match: re.Match) -> str:
        inner = match.group(1)
        return match.group(0) if re.search(r"[.,!?;:]", inner) else " "

    return re.sub(r"[ \t]{2,}", " ", INLINE_TITLE_RE.sub(repl, text)).strip()


# ---------------------------------------------------------------------------
# Perikop inline gaya TOBA: ringkasan pasal "I. … 1-4. II. … 5-10" dan
# penanda "(I.)" / "(II.)" di dalam teks ayat.

_ROMAN = "I|II|III|IV|V|VI|VII|VIII|IX|X"
INLINE_SECTION_RE = re.compile(rf"(?<![A-Za-z])({_ROMAN})\.\s*")
INLINE_MARKER_RE = re.compile(rf"\(({_ROMAN})\.\)")
INLINE_RANGE_RE = re.compile(r"(?<![\d:])(\d+)\s*[-\u2013]\s*(\d+)(?![\d:])")
INLINE_SINGLE_RE = re.compile(r"(?<![\d:])(\d+)\.\s*$")
# Rujukan silang dalam judul, mis. "(Poda 6:20-9:18)" / "(9:8-10:4)".
TITLE_CROSS_REF_RE = re.compile(r"\s*\([^)]*\d+\s*:\s*\d+[^)]*\)")
# Pembatas bagian besar dari sumber, mis. "A. Hata sipaingot parjolo ...".
TITLE_DIVISION_RE = re.compile(r"^[A-Z]\.\s+[^.]*\.\s*(.+)$")


def _clean_section_title(raw: str) -> str:
    text = re.sub(r"\s+", " ", raw).strip(" .;:-")
    division = TITLE_DIVISION_RE.match(text)
    if division and division.group(1).strip(" .;:-"):
        text = division.group(1)
    # Judul buku yang menempel pada ringkasan satu bagian, mis.
    # "ANGKA ENDE HANANANGKOK: PSALMEN 120-134 Alualu ...".
    text = re.sub(r"^.*?\bPSALMEN\s+\d+\s*[-\u2013]\s*\d+\s+", "", text)
    text = TITLE_CROSS_REF_RE.sub("", text)
    # Rentang ayat di akhir ringkasan tanpa penanda bagian, termasuk label
    # stanza di belakangnya (Mazmur 119: "... 1-176. -Alep").
    text = re.sub(r"\s+\d+\s*[-\u2013]\s*\d+\.\s*-[A-Za-z]+\s*$", "", text)
    text = re.sub(r"\s+\d+\s*[-\u2013]\s*\d+\.?\s*$", "", text)
    # Penomoran stanxa gabungan pada ringkasan Mazmur 119.
    text = re.sub(r"^I-XXII\.\s+", "", text)
    text = re.sub(r"\s+\d+\.\s*$", "", text)
    return re.sub(r"\s+", " ", text).strip(" .;:-")


def split_inline_sections(summary: str) -> list[tuple[str, str, int | None, int | None]]:
    """Pecah ringkasan pasal menjadi (romawi, judul, ayat_awal, ayat_akhir).

    Rentang ayat diambil dari angka di akhir tiap bagian; teks pembatas besar
    ("A.") dan rujukan silang dibuang dari judul. Bagian tanpa rentang tetap
    dikembalikan dengan ayat_awal = None.
    """
    parts = INLINE_SECTION_RE.split(summary or "")
    sections: list[tuple[str, str, int | None, int | None]] = []
    for index in range(1, len(parts), 2):
        roman = parts[index]
        body = parts[index + 1]
        start = end = None
        ranges = list(INLINE_RANGE_RE.finditer(body))
        if ranges:
            match = ranges[0]
            start, end = int(match.group(1)), int(match.group(2))
            title = body[: match.start()]
        else:
            single = INLINE_SINGLE_RE.search(body)
            if single:
                start = end = int(single.group(1))
                title = body[: single.start()]
            else:
                title = body
        title = _clean_section_title(title)
        if title:
            sections.append((roman, title, start, end))
    return sections


def strip_section_markers(text: str) -> str:
    """Buang penanda "(I.)" dari teks ayat dan rapikan spasi."""
    cleaned = INLINE_MARKER_RE.sub("", text or "")
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip()


def expand_inline_pericopes(chapters: dict, pericopes: dict) -> tuple[dict, dict]:
    """Ubah ringkasan pasal TOBA menjadi judul per bagian + teks tanpa penanda.

    Penanda di teks menjadi penentu posisi judul; rentang ayat di ringkasan
    hanya dipakai untuk bagian yang penandanya tidak ada. Ringkasan kedua di
    tengah pasal (penomoran ulang dari sumber) dihitung relatif ke ayat awal
    blok agar tidak menimpa bagian sebelumnya.
    """
    for chapter, verses in chapters.items():
        if not verses:
            continue
        entries = sorted(
            (pericopes.get(chapter) or []), key=lambda item: int(item[0])
        )
        max_verse = max(int(rec["verse"]) for rec in verses)
        marks: dict[int, list[str]] = {}
        for rec in verses:
            found = [m.group(1) for m in INLINE_MARKER_RE.finditer(rec["text"] or "")]
            if found:
                marks[int(rec["verse"])] = found
            rec["text"] = strip_section_markers(rec["text"])

        titles: dict[int, str] = {}
        for index, (base, summary) in enumerate(entries):
            base = int(base)
            limit = (
                int(entries[index + 1][0])
                if index + 1 < len(entries)
                else max_verse + 1
            )
            sections = split_inline_sections(summary or "")
            if not sections:
                # Ringkasan biasa tanpa penomoran: pertahankan sebagai judul.
                cleaned = _clean_section_title(summary or "")
                if cleaned:
                    titles.setdefault(base, cleaned)
                continue

            by_roman = {roman: (title, start, end) for roman, title, start, end in sections}
            # Blok lanjutan kadang menomori ulang bagian dari 1 (Daniel 4:5,
            # 1 Raja-raja 4:22). Mode ditentukan sekali per blok.
            first_start = next(
                (start for _, _, start, _ in sections if start is not None), None
            )
            relative = base > 1 and first_start is not None and first_start < base
            marked: set[str] = set()
            for verse in sorted(marks):
                if verse < base or verse >= limit:
                    continue
                for roman in marks[verse]:
                    if roman in by_roman:
                        titles.setdefault(verse, by_roman[roman][0])
                        marked.add(roman)

            for roman, (title, start, _end) in by_roman.items():
                if roman in marked or start is None:
                    continue
                start_abs = base + start - 1 if relative else start
                if start_abs < base or start_abs > max_verse:
                    continue
                # Rentang bisa melewati akhir pasal karena penomoran sumber
                # berbeda; posisi awal tetap dipakai selama masih di pasal ini.
                titles.setdefault(start_abs, title)

        if titles:
            pericopes[chapter] = [[verse, title] for verse, title in sorted(titles.items())]

    return chapters, pericopes
