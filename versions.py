"""Metadata terjemahan yang disajikan katalog `/api/translations`.

Sumber teks tiap versi (selain TB) diambil dari alkitab.mobi oleh
`scrape_version.py`, lalu dibangun oleh `build_content.py`.

`audio` mengikuti skema blok audio manifest (`alkitab-pwa/docs/backend.md`).
Hanya versi karaoke yang punya timing per ayat yang dicantumkan: tanpanya
klien tidak bisa menyorot ayat dan menolak memutar audio.
"""

# id -> metadata. Urutan di sini dipakai sebagai urutan katalog.
VERSIONS = {
    "ayt": {
        "name": "Alkitab Yang Terbuka",
        "abbreviation": "AYT",
        "language": "id",
        "audio": {
            "id": "ayt_ai",
            "name": "AYT Audio AI",
            "base_url": "https://media.sabda.org/alkitab_audio/ayt-ai",
            "karaoke_version": "ayt_ai",
            "has_timings": True,
            "testaments": ["PL", "PB"],
        },
    },
    "bis": {
        "name": "Bahasa Indonesia Sehari-hari",
        "abbreviation": "BIS",
        "language": "id",
        "audio": {
            "id": "bis",
            "name": "BIS Audio (PB)",
            "base_url": "https://media.sabda.org/alkitab_audio/bis",
            "karaoke_version": "bis",
            "has_timings": True,
            "testaments": ["PB"],
        },
    },
    "tl": {
        "name": "Terjemahan Lama",
        "abbreviation": "TL",
        "language": "id",
    },
    "milt": {
        "name": "Modified Indonesian Literal Translation",
        "abbreviation": "MILT",
        "language": "id",
    },
    "vmd": {
        "name": "Versi Mudah Dibaca",
        "abbreviation": "VMD",
        "language": "id",
    },
    "fayh": {
        "name": "Firman Allah Yang Hidup",
        "abbreviation": "FAYH",
        "language": "id",
    },
    "ende": {
        "name": "Alkitab Ende",
        "abbreviation": "ENDE",
        "language": "id",
    },
    "kskk": {
        "name": "Kitab Suci Komunitas Kristiani",
        "abbreviation": "KSKK",
        "language": "id",
    },
    "sb2010": {
        "name": "Shellabear 2010",
        "abbreviation": "SB2010",
        "language": "id",
        "audio": {
            "id": "sb2010",
            "name": "SB2010 Audio (PB)",
            "base_url": "https://media.sabda.org/alkitab_audio/shellabear",
            "karaoke_version": "sb2010",
            "has_timings": True,
            "testaments": ["PB"],
        },
    },
    "sbdr": {
        "name": "Shellabear 1912",
        "abbreviation": "SBDR",
        "language": "id",
    },
    "tmv": {
        "name": "Today's Malay Version",
        "abbreviation": "TMV",
        "language": "ms",
    },
    "avb": {
        "name": "Alkitab Versi Borneo",
        "abbreviation": "AVB",
        "language": "ms",
        "audio": {
            "id": "avb",
            "name": "AVB Audio (PB)",
            "base_url": "https://media.sabda.org/alkitab_audio/avb",
            "karaoke_version": "avb",
            "has_timings": True,
            "testaments": ["PB"],
        },
    },
    "jawa": {
        "name": "Alkitab Bahasa Jawa",
        "abbreviation": "JAWA",
        "language": "jv",
        # Teks identik dengan edisi 1981 di karaoke (id `jawa1981`).
        "audio": {
            "id": "jawa1981",
            "name": "Jawa 1981 Audio (PB)",
            "base_url": "https://media.sabda.org/alkitab_audio/jawa_davar",
            "karaoke_version": "jawa1981",
            "has_timings": True,
            "testaments": ["PB"],
        },
    },
    "sunda": {
        "name": "Alkitab Bahasa Sunda",
        "abbreviation": "SUNDA",
        "language": "su",
        # Tanpa audio: audio `sunda` di karaoke membaca terjemahan Sunda lain
        # ("Sarsilahna Isa Al Masih..."), bukan teks SUNDA di katalog
        # ("Ieu daptar karuhun-karuhun Yesus Kristus...").
    },
    "toba": {
        "name": "Alkitab Bahasa Batak Toba",
        "abbreviation": "TOBA",
        "language": "bbc",
        # Ringkasan pasal memakai "I./II." diikuti rentang ayat, dan teks ayat
        # diberi penanda yang sama; build memecahnya jadi judul per bagian.
        "inline_pericopes": True,
        "audio": {
            "id": "toba",
            "name": "Batak Toba Audio",
            "base_url": "https://media.sabda.org/alkitab_audio/batak_toba",
            "karaoke_version": "toba",
            "has_timings": True,
            "testaments": ["PL", "PB"],
        },
    },
    "bali": {
        "name": "Alkitab Bahasa Bali",
        "abbreviation": "BALI",
        "language": "ban",
        # Sumber memotong semua judul perikop jadi 5 karakter ("Ida S").
        "skip_pericopes": True,
        "audio": {
            "id": "bali",
            "name": "Bali Audio (PB)",
            "base_url": "https://media.sabda.org/alkitab_audio/bali",
            "karaoke_version": "bali",
            "has_timings": True,
            "testaments": ["PB"],
        },
    },
    "av": {
        "name": "King James Version",
        "abbreviation": "KJV",
        "language": "en",
        "audio": {
            "id": "kjv",
            "name": "KJV Audio",
            "base_url": "https://media.sabda.org/alkitab_audio/kjv",
            "karaoke_version": "kjv",
            "has_timings": True,
            "testaments": ["PL", "PB"],
        },
    },
    "nkjv": {
        "name": "New King James Version",
        "abbreviation": "NKJV",
        "language": "en",
    },
    "nasb": {
        "name": "New American Standard Bible",
        "abbreviation": "NASB",
        "language": "en",
    },
    "niv": {
        "name": "New International Version",
        "abbreviation": "NIV",
        "language": "en",
    },
    "esv": {
        "name": "English Standard Version",
        "abbreviation": "ESV",
        "language": "en",
    },
    "nlt": {
        "name": "New Living Translation",
        "abbreviation": "NLT",
        "language": "en",
    },
    "nrsv": {
        "name": "New Revised Standard Version",
        "abbreviation": "NRSV",
        "language": "en",
    },
    "hcsb": {
        "name": "Holman Christian Standard Bible",
        "abbreviation": "HCSB",
        "language": "en",
    },
    "net": {
        "name": "New English Translation",
        "abbreviation": "NET",
        "language": "en",
    },
    "leb": {
        "name": "Lexham English Bible",
        "abbreviation": "LEB",
        "language": "en",
    },
    "amp": {
        "name": "Amplified Bible",
        "abbreviation": "AMP",
        "language": "en",
    },
    "msg": {
        "name": "The Message",
        "abbreviation": "MSG",
        "language": "en",
    },
    "gnb": {
        "name": "Good News Bible",
        "abbreviation": "GNB",
        "language": "en",
    },
    "cev": {
        "name": "Contemporary English Version",
        "abbreviation": "CEV",
        "language": "en",
    },
    "cevuk": {
        "name": "Contemporary English Version UK",
        "abbreviation": "CEVUK",
        "language": "en",
    },
    "erv": {
        "name": "Easy-to-Read Version",
        "abbreviation": "ERV",
        "language": "en",
    },
    "bbe": {
        "name": "Bible in Basic English",
        "abbreviation": "BBE",
        "language": "en",
    },
    "reb": {
        "name": "Revised English Version",
        "abbreviation": "REB",
        "language": "en",
    },
    "gwv": {
        "name": "God's Word to the Nation",
        "abbreviation": "GWV",
        "language": "en",
    },
    "jawa2": {
        "name": "Alkitab Bahasa Jawa Sehari-hari",
        "abbreviation": "JAWA2",
        "language": "jv",
    },
    "madura": {
        "name": "Alkitab Bahasa Madura",
        "abbreviation": "MADURA",
        "language": "mad",
        "audio": {
            "id": "madura",
            "name": "Madura Audio (PB)",
            "base_url": "https://media.sabda.org/alkitab_audio/madura",
            "karaoke_version": "madura",
            "has_timings": True,
            "testaments": ["PB"],
        },
    },
    "bugis": {
        "name": "Alkitab Bahasa Bugis",
        "abbreviation": "BUGIS",
        "language": "bug",
    },
    "makasar": {
        "name": "Alkitab Bahasa Makasar",
        "abbreviation": "MAKASAR",
        "language": "mak",
        "audio": {
            "id": "makasar",
            "name": "Makasar Audio (PB)",
            "base_url": "https://media.sabda.org/alkitab_audio/makasar",
            "karaoke_version": "makasar",
            "has_timings": True,
            "testaments": ["PB"],
        },
    },
    "toraja": {
        "name": "Alkitab Bahasa Toraja",
        "abbreviation": "TORAJA",
        "language": "sda",
        "audio": {
            "id": "toraja",
            "name": "Toraja Audio (PB)",
            "base_url": "https://media.sabda.org/alkitab_audio/toraja",
            "karaoke_version": "toraja",
            "has_timings": True,
            "testaments": ["PB"],
            # Satu-satunya kitab PB yang punya audio: Matius (kanonik 40).
            "books": [40],
        },
    },
    "karo": {
        "name": "Alkitab Bahasa Batak Karo",
        "abbreviation": "KARO",
        "language": "btx",
        "audio": {
            "id": "karo",
            "name": "Batak Karo Audio (PB)",
            "base_url": "https://media.sabda.org/alkitab_audio/batak_karo",
            "karaoke_version": "karo",
            "has_timings": True,
            "testaments": ["PB"],
        },
    },
    "simalungun": {
        "name": "Alkitab Bahasa Batak Simalungun",
        "abbreviation": "SIMALUNGUN",
        "language": "bts",
        "audio": {
            "id": "simalungun",
            "name": "Batak Simalungun Audio (PB)",
            "base_url": "https://media.sabda.org/alkitab_audio/batak_simalungun",
            "karaoke_version": "simalungun",
            "has_timings": True,
            "testaments": ["PB"],
        },
        "skip_pericopes": True,
    },
    "ks2011": {
        "name": "Kitab Suci Revisi Shellabear 2011",
        "abbreviation": "KS2011",
        "language": "id",
    },
}

# Terjemahan default (manifest.json) tidak dibangun di sini.
DEFAULT_TRANSLATION_ID = "tb"
