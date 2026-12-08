# alkitab-api

Backend Flask untuk aplikasi Alkitab PWA. Tugas utamanya menyajikan
`manifest.json` + file ZIP berisi `alkitab_content.db` (SQLite) yang diunduh
sekali oleh aplikasi, lalu semua pencarian ayat jalan lokal di HP.

Satu-satunya endpoint per-ayat adalah tautan berbagi (`/api/verse` dan `/s/...`):
teks diambil on-demand dari API SABDA, tidak disimpan di database. Tidak ada
pencarian server-side, tidak ada auto-rebuild dari HTTP. Kontrak lengkapnya:
`../alkitab-pwa/docs/backend.md`.

---

## 1. Isi folder

```
alkitab-api/
  app.py                 # server Flask (beberapa endpoint, kontrak di backend.md)
  passenger_wsgi.py      # entry point cPanel/Passenger
  requirements.txt       # Flask saja
  .htaccess              # blokir akses web ke script & sumber

  scrape_version.py      # alkitab.mobi -> data/versions/<id>/<kitab>.json
  build_content.py       # data/versions/<id> -> db + zip + translations.json
  versions.py            # metadata tiap terjemahan + blok audio manifest
  books.py               # tabel 66 kitab (urutan, nama, file, jumlah pasal)
  schema_content.sql     # skema alkitab_content.db

  data/sabda_versions/   # cache HTML scrape (tidak di-deploy; dibuat ulang otomatis)
  data/versions/         # teks hasil scrape per terjemahan (jangan diedit manual)
  data/output/           # yang disajikan ke publik: db, zip, manifest.json,
                         #   translations.json (katalog tambahan)
```

Alur:

```
alkitab.mobi  --scrape_version.py-->  data/versions/<id>/  --build_content.py-->  data/output/
                                                                                   alkitab_<id>_v{N}.zip
                                                                                   translations.json
```

Paket TB memakai `manifest.json`; terjemahan tambahan (24 versi Indonesia/
daerah + 19 versi Inggris) masuk ke `translations.json`.
Tiap paket: 66 kitab, 1.189 pasal. Jumlah ayat mengikuti sumbernya: 31.102
untuk sebagian besar versi; MSG (31.021), BBE (31.086), HCSB (31.098), dan
GNB (31.101) tidak memuat beberapa ayat yang memang tidak ada di versi itu
(mis. Mrk 7:16, 1Sam 13:1). Ayat yang tidak ada dicatat di `"absent"` pada
JSON hasil scrape.

---

## 2. Prasyarat

- Python 3.11 atau lebih baru (`python3 -V`)
- Tidak perlu database server, tidak perlu Node, tidak perlu Redis

Cek versi:

```bash
python3 -V
```

---

## 3. Jalanin lokal (pertama kali)

```bash
cd alkitab-api

# 1. buat lingkungan Python khusus proyek (sekali saja)
python3 -m venv .venv

# 2. pasang Flask ke dalamnya (sekali saja)
.venv/bin/pip install -r requirements.txt

# 3. jalankan server
.venv/bin/python app.py
```

Server hidup di **http://127.0.0.1:5000**. Biarkan terminal terbuka.

Hentikan: `Ctrl+C`.

### Kenapa `.venv/bin/python`, bukan `python3`?

Flask dipasang di dalam folder `.venv/`, bukan di Python sistem. Kalau pakai
`python3 app.py` hasilnya:

```
ModuleNotFoundError: No module named 'flask'
```

Kalau tidak mau menulis `.venv/bin/` terus, aktifkan dulu:

```bash
source .venv/bin/activate     # prompt berubah, `python` sekarang = python proyek
python app.py
deactivate                    # kalau sudah selesai
```

### Kalau `.venv/` hilang atau rusak

Hapus foldernya, ulangi langkah 1–2 di atas. Tidak ada data yang hilang —
`.venv/` cuma berisi Python + Flask.

---

## 4. Tes API

Lewat browser:

- http://127.0.0.1:5000/api/health
- http://127.0.0.1:5000/api/translations
- http://127.0.0.1:5000/api/manifest
- http://127.0.0.1:5000/api/manifest?id=tb
- http://127.0.0.1:5000/api/download/alkitab_tb_v1.zip

Lewat terminal (terminal kedua, server tetap jalan):

```bash
curl http://127.0.0.1:5000/api/health
curl http://127.0.0.1:5000/api/translations
curl http://127.0.0.1:5000/api/manifest
curl "http://127.0.0.1:5000/api/manifest?id=tb"
curl -O http://127.0.0.1:5000/api/download/alkitab_tb_v1.zip

# ukuran & sha256 ZIP harus sama dengan yang tertulis di manifest.json
shasum -a 256 alkitab_tb_v1.zip
```

Endpoint:

| Metode | Path | Balasan |
|---|---|---|
| GET | `/api/health` | `{"status":"ok","manifest_exists":true,"translations":44}` |
| GET | `/api/translations` | `{"translations":[...]}` dari `translations.json` + manifest; **503** kalau kosong |
| GET | `/api/manifest` | isi `data/output/manifest.json`; dengan `?id=<id>` memilih entri katalog (**404** bila tak ada); **503** kalau belum di-build |
| GET | `/api/download/<nama>.zip` | file ZIP; 400 kalau bukan `.zip`, 404 kalau tidak ada |

Semua balasan diberi `Access-Control-Allow-Origin: *` (API read-only publik), jadi build
web Flutter boleh memanggil domain API ini langsung dari browser tanpa proxy.

---

## 5. Menambah / memperbarui terjemahan

Daftar versi ada di `versions.py` (36 entri di katalog). Versi saat ini:

- Indonesia/daerah: **TB**, **AYT**, **BIS**, **TL**, **MILT**, **VMD**,
  **FAYH**, **ENDE**, **KSKK**, **SB2010**, **SBDR**, **KS2011**, **TMV**,
  **AVB**, **JAWA**, **JAWA2**, **SUNDA**, **MADURA**, **BUGIS**, **MAKASAR**,
  **TORAJA**, **TOBA**, **KARO**, **SIMALUNGUN**, **BALI**
- Inggris: **KJV** (`av`), **NKJV**, **NASB**, **NIV**, **ESV**, **NLT**,
  **NRSV**, **HCSB**, **NET**, **LEB**, **AMP**, **MSG**, **GNB**, **CEV**,
  **CEVUK**, **ERV**, **BBE**, **REB**, **GWV**

Hanya versi yang punya timing karaoke per ayat yang diberi blok `audio`. Saat
ini 14 terjemahan ber-audio:

| Terjemahan | id audio | Folder media | Cakupan | Timing |
|---|---|---|---|---|
| TB | `tbsuara` | `tb_alkitabsuara` | PL + PB | lengkap |
| AYT | `ayt_ai` | `ayt-ai` | PL + PB | lengkap (`cd/` saja) |
| KJV (`av`) | `kjv` | `kjv` | PL + PB | lengkap |
| SB2010 | `sb2010` | `shellabear` | PB | lengkap |
| AVB | `avb` | `avb` | PB | lengkap (`cd/` saja) |
| BIS | `bis` | `bis` | PB | sebagian (ayat gabungan tak ber-timing) |
| BALI | `bali` | `bali` | PB | lengkap |
| MADURA | `madura` | `madura` | PB | lengkap |
| MAKASAR | `makasar` | `makasar` | PB | lengkap |
| TORAJA | `toraja` | `toraja` | PB | hanya Matius (26 kitab lain 502) |
| KARO | `karo` | `batak_karo` | PB | lengkap |
| SIMALUNGUN | `simalungun` | `batak_simalungun` | PB | lengkap |
| JAWA | `jawa1981` | `jawa_davar` | PB | lengkap |
| TOBA | `toba` | `batak_toba` | PL + PB | lengkap (`cd/` saja) |

Kolom Cakupan dipublikasikan sebagai `audio.testaments` (`["PL", "PB"]` atau
`["PB"]`) di manifest dan katalog, sehingga klien bisa menyembunyikan tombol
audio saat membuka kitab dari perjanjian yang tidak tersedia. Untuk versi yang
cakupannya tidak merata ada field opsional `books` (nomor kitab kanonik 1-66):
TORAJA memakai `"books": [40]` karena hanya Matius yang punya audio, sehingga
tombol audio tidak muncul di 26 kitab PB lainnya. Versi tanpa `books` dianggap
mencakup semua kitab di `testaments`.

Catatan: karaoke SABDA punya id `jawa` dan `malay` yang justru memutar audio
AYT — tidak dipakai; JAWA dipetakan ke edisi `jawa1981` (teksnya identik),
sedangkan `jawa2006` berbeda dari JAWA2 kita. Untuk versi ber-cakupan PB, pasal
PL mengembalikan **502** dari `/api/audio/timings` (memang belum ada audionya).
Versi lain tidak punya audio di karaoke SABDA.

**SUNDA sengaja tanpa audio**: karaoke `sunda` membaca terjemahan Sunda lain
("Sarsilahna Isa Al Masih..."), sedangkan teks SUNDA di katalog berbunyi "Ieu
daptar karuhun-karuhun Yesus Kristus..." (kemiripan teks 0,1-0,5), jadi audio
tidak dipetakan agar yang diputar tidak berbeda dari yang dibaca.

Catatan sumber: **TSI belum dipakai** karena teksnya belum lengkap di semua
sumber publik (alkitab.mobi 46 kitab, alkitab.sabda.org 46, eBible.org 48;
Albata menyatakan TSI lengkap baru 2027), sedangkan klien memakai daftar 66
kitab statis sehingga kitab kosong akan tampil. `kjv` di sumber adalah
interlinear (Strong), jadi KJV memakai id `av`. EVD, Phillips, Deibler, dan
Gullah hanya PB. MILT, SBDR, dan SUNDA tidak punya `paragraphtitle`, jadi
`pericope` ayatnya `NULL` (sama seperti TL).

Dua versi punya judul perikop yang tidak layak dipakai dan dimatikan lewat
`"skip_pericopes": True` di `versions.py`, sehingga `pericope` ayatnya `NULL`:
**BALI** (sumber memotong semua judul jadi 5 karakter: "Ida S", "Taman") dan
**SIMALUNGUN** (placeholder `Sambatni`/`(Sambatni)` di 463 ayat).

**TOBA** tidak lagi dimatikan. Sumber menyimpan ringkasan pasal berbentuk
"I. Judul 1-4. II. Judul 5-10" dan menaruh penanda `(I.)`/`(II.)` di ayat
awal tiap bagian. Dengan `"inline_pericopes": True`, `build_content.py`
memanggil `textclean.expand_inline_pericopes()`: penanda dibuang dari teks
ayat, ringkasan dipecah menjadi judul per bagian, dan posisi judul mengikuti
penanda di ayat (rentang dari ringkasan hanya dipakai bila penandanya tidak
ada). Hasilnya judul perikop TOBA tampil per bagian seperti TB, bukan satu
ringkasan panjang di awal pasal.

`build_content.py` juga membersihkan artefak judul dari sumber lewat
`clean_pericope()`: sisa `( ; )` (TORAJA), penanda `!!-`/`!!...` (KSKK), dan
placeholder `Sambatni` (SIMALUNGUN). `pericope_of()` mereset judul bawaan
(`carry`) setiap kali berpindah kitab, sehingga judul buku sebelumnya tidak
bocor ke buku berikutnya.

### Artefak teks ayat (`textclean.py`)

`scrape_version.py` dan `build_content.py` memakai `textclean.py` untuk
membersihkan artefak yang tampil sebagai “karakter aneh”:

| Artefak | Contoh | Perlakuan |
|---|---|---|
| Catatan sumber `<[...]>` / `<<...>>` | judul mazmur & kolofon KJV/NASB/NLT/NIV | dijadikan teks biasa (sebelumnya parser tag menyisakan `>`) |
| `!!-`, `!!—` | TOBA, KSKK, JAWA2 | diganti em dash `—` |
| Mojibake `Â`, `â€™`, `â€“`, `ï¿½` | MADURA, MILT, MSG | dikembalikan (`é`, `’`, `–`, dst.) |
| `!!(........)` | ENDE | dibuang |
| En dash dalam kata | KJV `us–ward`, `joint–heirs` | diganti hyphen |
| `[[EMPTY]]`, `[KOSONG]`, `[[OMITTED TEXT]]` | versi Inggris, ENDE, SBDR | ayat tidak disajikan (dicatat `absent`) |
| Penanda bagian `(I.)`, `(II.)` | TOBA | jadi judul perikop di ayat itu, penandanya dibuang dari teks |
| Judul perikop menempel di ayat | SIMALUNGUN Why 13:1 | dibuang saat versi ber-`skip_pericopes` |

Perubahan ini menaikkan nomor versi paket 24 terjemahan (KJV, NASB, NLT, NIV,
NKJV, AMP, LEB, ESV, NRSV, NET, REB, GNB, ERV, MSG, KSKK, TOBA, JAWA2, MILT,
MADURA, SBDR, ENDE, SB2010, SUNDA, SIMALUNGUN).

**Hak cipta:** KJV, BBE, dan GWV relatif bebas; versi Inggris lain (NIV, ESV,
NASB, NLT, NKJV, AMP, MSG, dll.) berhak cipta dan dilisensikan terbatas.
Pastikan lisensi/distribusi sesuai sebelum aplikasi dipublikasikan; hapus id
yang tidak diizinkan dari `versions.py` dan katalog.

Alur lengkap (contoh menambah versi baru `bbe`):

```bash
cd alkitab-api

# 1. tambahkan entri di versions.py (nama, singkatan, audio bila ada)
# 2. scrape teks + perikop dari alkitab.mobi (idempoten, HTML di-cache)
.venv/bin/python scrape_version.py bbe

# 3. bangun DB + ZIP + translations.json
.venv/bin/python build_content.py --translation bbe --version 1

# 4. cek endpoint
curl http://127.0.0.1:5000/api/translations
curl "http://127.0.0.1:5000/api/manifest?id=bbe"
```

Catatan:

- `scrape_version.py` mengambil 66 kitab sekaligus (teks + judul perikop).
  HTML yang sudah ada di `data/sabda_versions/` tidak diunduh ulang; hapus
  folder itu untuk mengambil versi terbaru dari sumber.
- `--version N` harus **lebih besar** dari versi di `translations.json` untuk
  terjemahan itu. Kalau memang mau menimpa versi yang sama: tambah `--force`.
- ZIP lama untuk terjemahan yang sama dihapus otomatis; ZIP terjemahan lain tetap.
- Build **gagal keras** kalau jumlah pasal beda dari `books.py`, ada ayat kosong,
  atau ada `(kitab, pasal, ayat)` duplikat.
- `build_content.py --translation tb --version N` membangun ulang paket default
dan menulis `manifest.json` (blok `audio` lama dipertahankan);
  `translations.json` tidak diubah untuk TB.
- Audio AYT hanya tersedia dalam kualitas `cd/` di media.sabda.org; server
  mempertahankan URL itu. Versi lain ditulis ulang ke `mobile/`
  (`MOBILE_AUDIO_VERSIONS` di `app.py`).
- Menambah/mengubah blok audio tanpa membangun ulang ZIP:
  `.venv/bin/python build_content.py --translation bis bali --catalogue-only`
  (metadata diambil dari `versions.py`, `content` lama dipertahankan).

---

## 6. Deploy ke cPanel (Phusion Passenger)

1. Upload ke hosting. Yang **wajib** hanya: `app.py`, `passenger_wsgi.py`,
   `requirements.txt`, `.htaccess`, dan `data/output/`.
   Tambahkan `books.py`, `versions.py`, `schema_content.sql`, `build_content.py`,
   `scrape_version.py`, `data/versions/` hanya kalau build ulang dilakukan di server.
   Jangan unggah `.venv/`, `__pycache__/`, `data/sabda/`, `data/sabda_versions/`
   (cache scrape), `.DS_Store`.
2. cPanel → **Setup Python App** → Python 3.11+ → application root = folder ini
   (mis. `public_html/alkitabdigital.my.id/api`), application startup file =
   `passenger_wsgi.py`.
3. cPanel membuat virtualenv sendiri di `~/virtualenv/<app root>/<versi>/`; pasang
   dependensi: `pip install -r requirements.txt` (menu "Run Pip Install", atau
   `source ~/virtualenv/<app root>/<versi>/bin/activate`).
4. Tidak ada path interpreter yang perlu diedit. `passenger_wsgi.py` hanya
   `from app import app as application`; Passenger yang memilih venv sesuai
   langkah 2. Kalau Flask tidak ketemu, berarti aplikasi cPanel belum diarahkan
   ke venv yang benar — perbaiki di menu Setup Python App, bukan di kode.
5. Pastikan `data/output/` bisa ditulis user cPanel (dibutuhkan saat build ulang).
6. Build di server (SSH), lalu cek `https://domain-anda.com/api/health`.

`python app.py` itu server development — jangan dipakai di produksi. Di server,
Passenger yang menjalankan `app.py` lewat `passenger_wsgi.py`.

`.htaccess` memblokir akses web ke `*.py`, `*.sql`, `*.md`, `*.log`, `lib/`,
`data/json/`, `data/reports/`, dan dotfiles. Yang boleh diakses hanya isi
`data/output/`.

---

## 7. Kalau ada masalah

| Gejala | Sebab / solusi |
|---|---|
| `ModuleNotFoundError: No module named 'flask'` | pakai `.venv/bin/python`, atau `source .venv/bin/activate` dulu |
| `/api/manifest` balas 503 | `data/output/manifest.json` belum ada → jalankan `build_content.py` |
| `/api/download/...zip` balas 404 | nama file salah, atau ZIP lama sudah dihapus saat rebuild |
| `GAGAL <id>: version N <= katalog lama` | naikkan `--version`, atau tambah `--force` |
| `GAGAL: data/versions/<id> belum ada` | jalankan `scrape_version.py <id>` dulu |
| `GAGAL <versi> <kitab>: ...` saat scrape | sumber alkitab.mobi berubah / jaringan; jalankan ulang (cache dipakai) |
| `Address already in use` | port 5000 dipakai proses lain: `pkill -f "python app.py"` |

Log build tahap 1 ada di `data/reports/clean_report.json` — tiap ayat yang berubah
dicatat lengkap dengan teks sebelum/sesudah.
