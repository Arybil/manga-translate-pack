# manga-translate-pack

Toolkit pribadi untuk pipeline manga: **download (comix.li / nhentai) → AI translate ke Indonesia
(Softkomik AI Translate) → package .cbz → upload chapter**. Bisa dipakai lewat Hermes (skills) atau
langsung dari terminal (`mt` CLI).

## Isi

```
bin/mt                       # CLI: comix | nhentai | search | nhentai-download | download | translate | upload | batch | status
scripts/
  comix_cdp.py               # download chapter comix.li via CDP (standalone, butuh browser :9222)
  comix_dl_helper.py         # helper download comix untuk dipakai di dalam browser_exec (Hermes)
  nhentai_dl.py              # download gallery nhentai (API v2, HTTP murni)
  nhentai_search.py          # cari gallery nhentai lewat API v2
  manga_to_translate.py      # orkestrator nhentai: download → resolve slug → translate → cbz → upload
  softkomik_ai_translate.py  # translate per halaman (1 AI credit/halaman)
  softkomik_upload_chapter.py# upload zip chapter ke komik (background job)
  softkomik_create_comic.py  # bikin judul komik baru
  run_batch_chapters.py      # batch pairs.txt: translate → cbz → upload → poll → verify
  dl_generic.py              # downloader comix.li batch (pairs.txt) ke ~/downloads/comix/<cid>
  pipeline_generic.py        # pipeline 2-proses: tunggu download → translate → cbz → upload → poll
  mangafire_cdp.py           # downloader mangafire.to via CDP (reader swiper lazy-load)
  pipeline_mangafire.py      # pipeline mangafire: download → translate → cbz → upload → poll
  bavel_split_upload.py      # upload zip besar dengan dipecah ≤85 MB per part (anti Cloudflare 413)
skills/
  media/manga-auto-translate/    # skill: flow end-to-end
  media/comix-li-download/       # skill: download comix.li
  media/nhentai-download/        # skill: download nhentai (+ scripts/nhentai_dl.py)
  web/softkomik-ai-translate/    # skill: API translate + upload chapter
env.example                  # template ~/.softkomik.env
install.sh                   # installer (skills + scripts + CLI mt)
```

## Instalasi

```bash
git clone https://github.com/Arybil/manga-translate-pack.git
cd manga-translate-pack
bash install.sh                # skills -> ~/.hermes/skills, scripts -> ~, mt -> ~/.local/bin
pip install requests websockets
```

Isi sesi Softkomik di `~/.softkomik.env` (mode 600):

```
SOFTKOMIK_COOKIE=Bearer <token dari cookie tokkey>
SOFTKOMIK_EMAIL=isi@email.com
```

Ambil cookie: `POST https://member.softkomik.co/api/login` body `{"email":…,"password":…}` →
respons `{token,user}` → cookie `tokkey = Bearer <token>` (berlaku ~360 hari).

Untuk download comix.li butuh browser dengan remote debugging (mis. Steel Browser di
`http://127.0.0.1:9222`, override `--cdp` / env `CDP_URL`).

## Contoh lengkap: nhentai ke Softkomik

1. **Install** repo dan CLI:

   ```bash
   git clone https://github.com/Arybil/manga-translate-pack.git
   cd manga-translate-pack
   bash install.sh
   pip install requests websockets
   ```

2. **Siapkan sesi Softkomik** di `~/.softkomik.env`. Isi `SOFTKOMIK_COOKIE` dengan nilai cookie
   `tokkey` yang diawali `Bearer `, lalu batasi izin file:

   ```bash
   nano ~/.softkomik.env
   chmod 600 ~/.softkomik.env
   mt --help
   ```

   Akun Softkomik harus sudah punya komik tujuan. Ambil slug dari URL dashboard komik, misalnya
   `member.softkomik.co/dashboard/my-komik/<slug>`.

3. **Cari gallery** dari terminal. Ganti teks pencarian sesuai kebutuhan; hasil menampilkan ID,
   jumlah halaman, dan judul:

   ```bash
   mt search "kata kunci" --limit 10
   ```

4. **Download tanpa AI** dengan ID hasil pencarian. File halaman masuk ke
   `~/downloads/nhentai/<id>_<judul>/`, dan CBZ dibuat di direktori induknya:

   ```bash
   mt nhentai-download <id>
   ```

   Untuk memeriksa hasil, jalankan `ls -lh ~/downloads/nhentai/`. Gallery bertag `lolicon` atau
   `shotacon` ditolak oleh downloader.

5. **Jalankan translate dan package** dengan URL sumber dan slug komik tujuan. Setelah selesai,
   terminal interaktif akan meminta pilihan upload atau simpan lokal:

   ```bash
   mt nhentai "https://nhentai.net/g/<id>/" --slug <slug-komik>
   ```

   Pilih `u` untuk langsung upload ke Softkomik, atau tekan Enter / pilih `s` untuk menyimpan
   gambar terjemahan dan file `.cbz` di komputer saja. Tanpa terminal interaktif, hasil otomatis
   disimpan lokal dan tidak diupload. Untuk melewati prompt, gunakan salah satu opsi berikut:

   ```bash
   # langsung upload; chapter berikutnya dipilih otomatis bila --chapter tidak diberikan
   mt nhentai "https://nhentai.net/g/<id>/" --slug <slug-komik> --upload

   # simpan lokal saja
   mt nhentai "https://nhentai.net/g/<id>/" --slug <slug-komik> --no-upload
   ```

   Translate menggunakan 1 AI credit per halaman.

6. **Verifikasi chapter** di Softkomik:

   ```bash
   mt status <slug-komik>
   ```

   Perintah menampilkan jumlah chapter, chapter terbaru, dan jumlah file tiap chapter.

## Pakai (CLI manual)

```bash
# satu chapter comix.li: download + translate + cbz, lalu pilih upload atau simpan lokal
mt comix "https://comix.li/title/<slug>/<cid>-chapter-<n>" \
    --slug <komik-slug> --chapter <n> [--title "Judul"] [--workers 4]

# pilihan tanpa prompt: --upload atau --no-upload
mt comix "<url-chapter>" --slug <komik-slug> --chapter <n> --upload
mt comix "<url-chapter>" --slug <komik-slug> --chapter <n> --no-upload

# hanya download
mt download "https://comix.li/title/<slug>/<cid>-chapter-<n>" --out ~/downloads/comix/<cid>

# translate folder / upload folder
mt translate ~/downloads/comix/<cid> --slug <komik-slug> [--limit 2] [--force]
mt upload ~/downloads/comix/<cid>_id --slug <komik-slug> --chapter <n> [--title "Judul"]

# batch banyak chapter (pairs.txt: "<cid> <chapter>" per baris)
mt batch pairs.txt --slug <komik-slug> [--title "Judul"]

# nhentai full flow
mt nhentai 192845 --slug <komik-slug> [--chapter <n>]

# cari gallery (hasil: ID, jumlah halaman, judul; --json untuk output JSON)
mt search "judul atau kata kunci" --limit 20 --page 1

# download gallery dan buat CBZ tanpa AI translate atau upload
mt nhentai-download 192845
mt nhentai-download "https://nhentai.net/g/192845/" --out ~/downloads/nhentai --workers 6
# opsional: hanya simpan halaman, tanpa membuat CBZ
mt nhentai-download 192845 --no-cbz

# cek state komik + balance
mt status <komik-slug>
```

Tanpa CLI, script bisa dipanggil langsung (`python3 scripts/softkomik_ai_translate.py --help`).

### Batch paralel (banyak chapter sekaligus)

Untuk rentang besar (mis. 16 chapter), download dan translate bisa jalan bersamaan:

```bash
printf '6884883 26\n6884988 27\n6885096 28\n' > pairs.txt
# 1) downloader: tulis baris "chN OK files=<n>" ke log
python3 scripts/dl_generic.py pairs.txt <comix-title-slug> dl.log &
# 2) pipeline: tunggu baris itu, lalu translate → cbz → upload → poll per chapter
python3 scripts/pipeline_generic.py pairs.txt <softkomik-slug> "Judul Komik" dl.log batch.log &
```

`pairs.txt` diambil dari halaman title comix (`a[href*="-chapter-"]` → `<cid> <n>`).
Pipeline memverifikasi tiap job upload lewat `GET /api/member/my-komik/<slug>` dan
menulis ringkasan `=== VERIFY chapters=N latest=NNN nums=[...]` di `batch.log`.

## Pakai lewat Hermes

Setelah `install.sh`, skill tersedia di Hermes: `manga-auto-translate`, `comix-li-download`,
`nhentai-download`, `softkomik-ai-translate`. Di `browser_exec`, download comix bisa lewat
`~/comix_dl_helper.py` (resep sama dengan `comix_cdp.py`).

## Biaya & aturan penting

- Translate = **1 AI credit/halaman** dari pool `credits` (≈200k), bukan saldo USD.
- Resume: halaman yang sudah ada di folder `--out` dilewati (0 credit). **Resume bergantung pada
  folder `--out`**, jadi pakai path yang sama kalau mengulang.
- Ekstensi hasil ikut sumber (`.webp` → `.webp`).
- Halaman tinggi dipecah server: N halaman sumber → ~2N file (`-part-0001/-part-0002` + banner
  `99999.webp`). Normal.
- Job upload bisa `gone` dari `chapter-upload-jobs` (list server dipotong) padahal chapter sudah
  masuk — verifikasi lewat `GET /api/member/my-komik/<slug>`, jangan upload ulang.
- `mt search` dan `mt nhentai-download` adalah alur manual tanpa AI; downloader menolak gallery
  yang respons API-nya memuat tag `lolicon` atau `shotacon`.
- Komik tujuan harus sudah ada di akun. Bikin baru:
  `python3 ~/softkomik_create_comic.py --title "…" --author "…" --genres "Action,Fantasy" --cover <halaman1>`.

## .gitignore

`*.env`, `*.cbz`, `downloads/`, `__pycache__/`, `*.log` tidak di-commit.

## License

MIT
