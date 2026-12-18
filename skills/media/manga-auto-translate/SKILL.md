---
name: manga-auto-translate
description: "Use when auto-translating a downloaded manga end to end."
version: 2.0.0
author: "Hermes (HUMANISTYZERO)"
license: MIT
metadata:
  hermes:
    tags: [manga, nhentai, comix, softkomik, pipeline, translate]
    related_skills: [comix-li-download, nhentai-download, softkomik-ai-translate]
---

# Manga auto-translate pipeline (download → translate → upload)

## When to Use

User drops a manga link (comix.li chapter / nhentai gallery) plus a Softkomik comic slug
(`member.softkomik.co/dashboard/my-komik/<slug>`) and wants the chapter translated to Indonesian
and uploaded. Deliverable = translated page images + .cbz, chapter live on Softkomik — not a plan.

## Flow (3 sumber, 1 tujuan)

```
comix.li chapter ──(browser/CDP)──┐
mangafire chapter ──(CDP+curl)───┤─> translate (Softkomik AI, 1 credit/hal) ─> .cbz ─> upload chapter ─> poll job ─> verify
nhentai gallery ──(API v2 HTTP)───┘
```

Tiga script inti (semua di `scripts/`, ada di `$MT_SCRIPTS` / `~/` / `.local/share/manga-translate-pack/scripts`):

| script | fungsi |
|---|---|
| `comix_cdp.py` | download chapter comix.li lewat CDP (standalone, butuh browser :9222) |
| `softkomik_ai_translate.py` | translate per halaman → `<out>/NNN_id.<ext>` + `translate.jsonl` |
| `softkomik_upload_chapter.py` | zip `softkomik-0001.<ext>` → POST add-chapter (job background) |
| `manga_to_translate.py` | orkestrator nhentai (download + resolve slug + translate + cbz + upload) |
| `run_batch_chapters.py` | loop `pairs.txt` (`<cid> <chapter>`): translate → cbz → upload → poll |
| `softkomik_create_comic.py` | bikin judul baru kalau slug belum ada |
| `mangafire_cdp.py` | download chapter mangafire.to via CDP (swiper slide + curl `Referer`) |
| `pipeline_mangafire.py` | loop `pairs.txt` mangafire (`<chapter-slug> <n>`) → download → translate → cbz → upload → poll |

## Cara tercepat: CLI `mt`

```bash
# satu chapter comix.li: download + translate + cbz, then choose upload or local save
mt comix "https://comix.li/title/<slug>/<cid>-chapter-<n>" --slug <komik-slug> --chapter <n>

# skip prompt and choose explicitly
mt comix "https://comix.li/title/<slug>/<cid>-chapter-<n>" --slug <komik-slug> --chapter <n> --upload
mt comix "https://comix.li/title/<slug>/<cid>-chapter-<n>" --slug <komik-slug> --chapter <n> --no-upload

mt status <komik-slug>          # chapter, latest, balance
mt download "<comix-url>" [--out DIR]
mt translate DIR --slug <slug> [--workers 4] [--limit 2]
mt upload DIR --slug <slug> --chapter N [--title "Judul"]
mt batch pairs.txt --slug <slug> [--title "Judul"]
mt nhentai 192845 --slug <slug> [--chapter N]
```

`--title` kosong = diambil otomatis dari detail komik. `--note` default KOSONG (user minta cukup
nomor chapter saja).

## Batch multi-chapter — cek state dulu sebelum mulai

User bisa minta rentang (`ch2-15`) padahal sebagian sudah diupload sesi sebelumnya dan pipeline
lama masih jalan. Sebelum download/translate apa pun:

1. Detail komik → nomor yang sudah ada: `GET /api/member/my-komik/<slug>` → root `chapters[]`,
   field `chapter` = string zero-padded (`"006"`). Bandingkan dengan rentang yang diminta → kerjakan
   hanya angka yang bolong (upload ulang = chapter dobel).
2. Cek pipeline hidup: `ps aux | grep -E 'pipeline_|run_batch_chapters|comix_cdp|softkomik_ai_translate'`
   dan log `~/.hermes/cache/scratch/batch_*.log` + `dl_*.log`. Kalau ada yang jalan, JANGAN mulai
   ulang — pantau log itu sampai selesai, lalu verifikasi.
3. File lokal bisa sudah lengkap: `~/downloads/comix/<cid>` / `<cid>_id` — resume translate memakai
   `--out` yang sama (halaman yang ada dilewati, 0 credit).

Pola 2-proses untuk banyak chapter (lebih cepat daripada `run_batch` seri): downloader menulis
`chN OK files=<count>` ke log scratch; proses pipeline (translate → cbz → upload → poll) menunggu
baris itu, jadi download chapter N+1 jalan sambil translate chapter N. `pairs.txt` (`<cid> <n>` dari
`a[href*="-chapter-"]` halaman title comix) disimpan di scratch.

Script siap pakai: `scripts/dl_generic.py <pairs> <comix-title-slug> <dl.log>` jadi background +
`scripts/pipeline_generic.py <pairs> <softkomik-slug> "<judul>" <dl.log> <batch.log>` background
(keduanya ada di repo `Arybil/manga-translate-skills`, `~/manga-translate-pack/scripts`, dan `~`).

**Chapter desimal**: kalau comix punya chapter desimal di dalam rentang (mis. 30.5 di antara 30–31),
ikut upload juga (`--chapter 30.5`) — Softkomik menerimanya (nomor tersimpan sebagai string, mis.
`"030.5"`). Nomor chapter di API berupa string zero-padded (`"026"`, `"030.5"`) — panggil `float()`
sebelum sort/filter, jangan regex angka polos.

**Label angka 10 tidak 3 digit**: upload `--chapter 10` tersimpan sebagai `"0010"` sementara 9 dan 11
tetap `"009"` / `"011"`; chapter lama bisa punya label lain untuk angka sama (mis. `"010"`).
Bandingkan selalu numerik (`int(float(label))`) dan hitung duplikat dengan `Counter` atas angka itu —
jangan menyimpulkan ch10 hilang/dobel cuma dari bentuk string labelnya.

**Komik ada tapi 0 chapter** (`chapters: []`, 200) itu sah — langsung upload chapter pertama, tidak
perlu bikin komik baru.

Nunggu pipeline di terminal: foreground call terputus di ~420 dtk walau `timeout=600` — pecah wait
loop ≤ ~5 menit per call (`for i in $(seq 1 34); do pgrep -f pipeline_... >/dev/null || break; sleep 10; done;
tail ~/.hermes/cache/scratch/batch_*.log`), atau jalankan di background + notify.

## Repo publik & sinkronisasi

- https://github.com/Arybil/manga-translate-skills — assembled skill pack (skills/ + scripts/ + bin/mt + install.sh), repo utama.
- https://github.com/Arybil/manga-translate-pack — pack lama (isi sama + riwayat commit).

Setelah mengubah SKILL.md di `~/.hermes/skills`, salin juga ke `skills/<...>/SKILL.md` di
`~/manga-translate-pack`, commit, push — dua repo itu sekarang punya skill yang sama.

## Tanpa CLI (script langsung)

```bash
# comix.li: download dulu (1 chapter per call)
python3 scripts/comix_cdp.py "https://comix.li/title/<slug>/<cid>-chapter-N" --out ~/downloads/comix/<cid>
# translate
python3 scripts/softkomik_ai_translate.py --dir ~/downloads/comix/<cid> --slug <slug> \
    --out ~/downloads/comix/<cid>_id --translator deepseek --workers 4
# cbz (store-only)
cd ~/downloads/comix/<cid>_id && zip -q -0 ../<cid>_id_translated.cbz *_id.*
# upload (nomor chapter = nomor di URL comix)
python3 scripts/softkomik_upload_chapter.py --dir ~/downloads/comix/<cid>_id \
    --slug <slug> --title "<judul>" --chapter <n> [--note ""]

# nhentai translate + package, then choose upload or local save in an interactive terminal
python3 scripts/manga_to_translate.py https://nhentai.net/g/192845/1/ [--slug <slug>] [--limit 2]

# skip the prompt and choose explicitly
python3 scripts/manga_to_translate.py 192845 --slug <slug> --upload
python3 scripts/manga_to_translate.py 192845 --slug <slug> --no-upload
```

Output: `~/downloads/nhentai/<id>_<slug>/` & `<id>_<slug>_id/`, atau `~/downloads/comix/<cid>/` &
`<cid>_id/`, cbz `<...>_translated.cbz`. Upload: `202` → poll job → `completed` → chapter tampil
di `GET /api/member/my-komik/<slug>`.

## Comix.li: ambil daftar chapter

Daftar chapter = halaman title (`?group_id=…` kalau multi-group), link `a[href*="-chapter-"]`:
`/title/<slug>/<cid>-chapter-<n>` → pasangan `("<cid>", "<n>")`. Ambil lewat browser (Cloudflare).
List ber-paginasi (`&page=N`): ambil semua halaman sampai link mau berulang (44 chapter = page 1–4),
dedupe per href lalu sort numerik. Kalau judul comix beda dari judul Softkomik (judul EN vs judul
lokal) cek alt title di detail komik Softkomik dulu sebelum menyimpulkan salah judul.

## Mangafire: sumber chapter ketiga

URL chapter: `mangafire.to/title/<id>-<slug>/chapter/<chapter-slug>` — slug huruf acak, bukan nomor.
Reader = swiper lazy-load; jumlah slide ≠ jumlah halaman (slide spread bisa 2 gambar).

```bash
python3 ~/mangafire_cdp.py <chapter-slug|url> --out ~/downloads/mangafire/<chapter-slug>
python3 ~/pipeline_mangafire.py <pairs> <softkomik-slug> "<judul>" <log>
```

`pairs` mangafire = baris `<chapter-slug> <nomor>` (bukan cid angka). Output: `~/downloads/mangafire/
<slug>/` → `<slug>_id/` → `<slug>_id_translated.cbz`. Selector, curl Referer, dan detail opsi:
`references/mangafire.md`.

## Prasyarat

- `~/.softkomik.env` mode 600: `SOFTKOMIK_COOKIE=<nilai cookie tokkey apa adanya, sudah termasuk "Bearer ">`
  + `SOFTKOMIK_EMAIL`. Sesi kedaluwarsa → `POST /api/login {email,password}` → tulis ulang cookie.
- Komik tujuan **sudah ada** di akun. Belum ada → `softkomik_create_comic.py` (cover = halaman 1
  yang benar-benar ada; cek ekstensinya dulu) → slug dibentuk server `<judul>-bahasa-indonesia`.
- `pip install requests` (+ `websockets` untuk comix CDP).
- Cek kesiapan: jangan jawab dari ingatan — probe: script ada, env mode 600, `GET
  /api/member/my-komik` balas 200.

## Biaya & throughput

- Translate = **1 AI credit / halaman** dari pool `credits` (~200k), bukan saldo USD.
- 4 worker ≈ 2–3 s/halaman (112 hal ≈ 3,5 menit). Resume: halaman yang sudah ada di folder output
  dilewati (0 credit); `--force` untuk render ulang. **Resume bergantung pada `--out`, bukan URL** —
  kalau mengulang, pin `--out` yang sama.
- Upload job: 27 hal ≈ 1–2 menit, 100+ hal ≈ 2–4 menit `processing` sebelum `completed`.
- Banyak chapter → `run_batch_chapters.py` / `mt batch` di background
  (`terminal(background=true, notify=true)`), poll log.

## Jebakan operasional

- **`~/.softkomik.env` cookie 401 padahal browser masih login**: token di browser segar. Ambil ulang tanpa
  password: buka `member.softkomik.co/dashboard/my-komik` di Steel (:9222), `document.cookie` → regex
  `tokkey=([^;]+)`, tulis balik ke env (chmod 600). API juga butuh **header `Cookie: tokkey=Bearer …`**;
  kirim `Authorization` saja balas `401 Login diperlukan`.
- **Zip > ~100 MB ditolak Cloudflare 413 `Payload Too Large`** di `add-chapter` (terukur: zip 385 MB
  untuk 629 hal / majalah anthology). Tetap ter-translate & ter-zip normal — pecah hasil `_id` jadi
  beberapa part ≤ ~85 MB (akumulasi ukuran file), upload tiap part sebagai chapter terpisah
  (ch1..chN). 85 MB lolos 202; proses per part 100–150 hal bisa 4–10 menit `processing`.
- - **Sumber nhentai vs comix**: `run_batch_chapters.py` / `mt batch` mencari folder sumber di
  `~/downloads/comix/<cid>` dulu, lalu `~/downloads/nhentai/<cid>_*`. Pair file cukup `<id> <chapter>`
  untuk dua-duanya.
- **Job upload bisa hilang dari `/api/member/chapter-upload-jobs`** (list server dipotong: cuma ~20
  job terakhir). Jangan anggap gagal — cek detail komik: chapter dengan nomor itu ada dan `imageSrc`
  terisi = completed. `run_batch_chapters.py` / `mt` sudah menangani ini; `pipeline_generic.py`
  membandingkan nomor chapter sebagai angka (label `"005"` vs argumen `5`) lalu tetap poll 9× sebelum
  menyatakan `gone`.
- **Ekstensi hasil ikut sumber** (`.webp` → `.webp`). Jangan hardcode `.jpg`.
- **Halaman tinggi dipecah server**: N halaman sumber → ~2N file (`-part-0001/-part-0002` + banner
  `99999.webp`). Normal, bukan duplikat. Verifikasi pakai jumlah halaman sumber, bukan `imageSrc`.
- **Download comix harus dari page context** (Cloudflare 403 untuk curl). Lazy-load hanya jalan
  kalau `.rpage-progress__seg` diklik 1× per halaman (1 detik cukup) — scroll sintetis tidak memicu.
- **Satu chapter comix per browser call** (chapter 25–100 hal ≈ 1–2 menit). Di Hermes `browser_exec`
  + `~/comix_dl_helper.py`; standalone pakai `comix_cdp.py` (CDP :9222). Chapter 70–100 hal: max 2
  per call; chapter ~27 hal: 3 per call aman.
- **Reader kosong** (`segments=0`) bukan 404 — reload/navigate ulang lalu tunggu.
- **Browser daemon timeout** saat RAM penuh: tutup tab lewat CDP (`/json/list` → `/json/close/<id>`)
  lalu reload harness; file yang sudah tertulis tetap ada, lanjutkan chapter yang terputus.
- **SFX Jepang** tidak diterjemahkan default; kirim `--prompt "terjemahkan semua onomatopoeia"` kalau
  diminta. Cek 1 halaman dengan vision sebelum klaim "bersih" — overlay bisa bertumpuk di sampul.

## Verify sebelum lapor

1. Jumlah `*_id.<ext>` == jumlah halaman sumber; magic bytes valid (JPEG/PNG/WEBP).
2. `selesai: ok=N fail=0 credit_terpakai=N`.
3. Upload: job `completed` (atau chapter ada + `imageSrc` terisi kalau job `gone`).
4. Detail komik: `chapters` bertambah, `latest_chapter` sesuai, tidak ada nomor bolong.
5. Kutip 2–3 pasangan `originalText → text` dari `translate.jsonl`.

## Format laporan ke user

Angka + path saja, daftar pendek: halaman + MB, ok/fail + credit terpakai, chapter + id + jumlah
file, state (jumlah chapter, latest), path output + `.cbz`. Tanpa paragraf penjelasan, tanpa saran
tambahan kecuali diminta.
