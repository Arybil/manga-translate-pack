---
name: comix-li-download
description: "Use when downloading a chapter from comix.li reader."
version: 2.0.0
author: "Hermes (HUMANISTYZERO)"
license: MIT
metadata:
  hermes:
    tags: [comix, manga, downloader, browser, cloudflare, cdp]
    related_skills: [manga-auto-translate, softkomik-ai-translate]
---

# comix.li chapter download (browser-required)

## When to Use

User gives `comix.li/title/<slug>/<cid>-chapter-<n>` and wants the pages downloaded (usually to
translate + upload to Softkomik). Deliverable = 1 webp/jpg per page in
`~/downloads/comix/<cid>/`, named `001.webp`, `002.webp`, …

## Kenapa harus lewat browser

- Gambar ada di `https://pq<N>.<random-domain>.site/hi/<token>`; curl/requests dari host ini dapat
  **403 Cloudflare**, browser dapat 200 → fetch harus dari dalam page context.
- API chapter `/api/v1/chapters/<chapterId>?v=2&w=ff01&_=<token>` membalas **biner terenkripsi**
  (`x-enc: 3`, bukan gzip/zstd) dan `_` terikat URL persis. Decrypt tidak diekspos — jangan buang waktu.

## Cara 1 — standalone CLI (CDP, tanpa Hermes)

```bash
python3 scripts/comix_cdp.py "https://comix.li/title/<slug>/<cid>-chapter-<n>" \
    --out ~/downloads/comix/<cid> [--cdp http://127.0.0.1:9222]
# atau: mt download "<url>" --out DIR
```

Butuh browser dengan remote debugging (Steel Browser default `http://127.0.0.1:9222`) dan
`pip install websockets`. Script buka tab baru via `PUT /json/new`, `Page.navigate`, klik tiap
`.rpage-progress__seg` (1 detik), panen `src` `.rpage-page img`, fetch per batch 8 di page context,
tulis file, retry 2× untuk yang gagal, lalu tutup tab. Output JSON: `{ok, segments, files, mb,
missing_src, failed_fetch}`.

## Cara 2 — di dalam Hermes (`browser_exec` + helper)

```python
import sys; sys.path.insert(0, "/home/administrator")
import comix_dl_helper as C
r = C.download_chapter(url="https://comix.li/title/.../<cid>-chapter-N", cid="<cid>",
    outdir="/home/administrator/downloads/comix/<cid>",
    scratch_json="/home/administrator/.hermes/cache/scratch/comix_<cid>_urls.json",
    goto_url=goto_url, js=js, wait_for_load=wait_for_load, ensure_real_tab=ensure_real_tab)
```

Resep manual (kalau tanpa helper): `goto_url(url)` → tunggu 14 s (kalau `.rpage-progress__seg` == 0,
goto ulang + 16 s) → klik segmen `i` untuk `i in range(n)` dengan jeda 1.05 s → harvest
`[...document.querySelectorAll('.rpage-page')].map(d => ({p: d.dataset.page, src: img.src}))` →
simpan URL ke scratch JSON → fetch batch 8 di page context (async IIFE + `awaitPromise`) → tulis
`f"{int(p):03d}{ext}"` (ext dari content-type). Terukur: 35 hal / 22 MB sekali jalan, 0 gagal.

Batas per call: chapter ~27 hal → 3 chapter per `browser_exec` aman; chapter 70–100 hal → maks 2 per
call. Setelah selesai `goto_url("about:blank")` untuk melepas memori.

## Jebakan

1. **Lazy load hanya jalan kalau yang scroll adalah reader sendiri** — `scrollTo`/`WheelEvent` sintetis
   tidak memicu (img tetap 3). Yang memicu: klik `.rpage-progress__seg` per halaman.
3. **Halaman kosong** (`segments=0`, body kosong, html ~10KB) bukan 404 — navigate ulang + tunggu.
3b. **`ok:true` tapi `files:0`** (segments > 0, dir kosong) — fetch batch di page context gagal tanpa
   error. Retry chapter yang sama sekali lagi (hapus dir dulu); percobaan kedua normal. Selalu cek
   `files > 0`, jangan percaya `ok` saja.
3. **Daemon browser timeout** saat RAM penuh: `curl http://127.0.0.1:9222/json/list` →
   `curl http://127.0.0.1:9222/json/close/<id>` → `browser-harness --reload`; file yang sudah
   tertulis tetap ada, lanjutkan chapter yang terputus.
4. **CDP `Input.dispatchMouseEvent` (wheel) sering timeout** — jangan diandalkan.
5. **Chapter volume** (`-chapter-0`) bisa berisi beberapa chapter (mis. 174 gambar = ch4+ch5); pecah
   manual dan renumber `001..N`.
6. **Daftar chapter per group**: `?group_id=<id>` (Official biasanya `9897`), baca
   `a[href*="-chapter-"]` → `("<cid>", "<n>")`. `?page=2` = 8 chapter pertama.

## Verifikasi

- `ls <out> | wc -l` == `segments` == `files`; `missing_src == []`, `failed_fetch == []`.
- Semua file `RIFF…WEBP` (atau magic sesuai ext), tidak ada file < 1 KB (kecuali halaman kosong asli).
- Lanjut ke `manga-auto-translate` (translate + upload).
