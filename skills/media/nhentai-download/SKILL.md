---
name: nhentai-download
description: "Use when downloading an nhentai gallery from a link."
version: 2.0.0
author: "Hermes (HUMANISTYZERO)"
license: MIT
metadata:
  hermes:
    tags: [nhentai, downloader, scraping, cbz]
    related_skills: [manga-auto-translate, softkomik-ai-translate]
---

# nhentai download (all pages, pure HTTP)

## When to Use

User drops an `nhentai.net/g/<id>` link (any page number, or just the ID) and asks to download /
save / ambil semua. Also for resume — existing files are skipped.

## One command

```bash
python3 scripts/nhentai_dl.py 192845
python3 scripts/nhentai_dl.py https://nhentai.net/g/192845/1/ --out ~/downloads/nhentai --workers 6
```

Output: `~/downloads/nhentai/<id>_<slug>/NNN.<ext>` + `<id>_<slug>.cbz` (store-only).

## API (verified 2026-12)

1. Legacy API mati: `GET /api/gallery/<id>` → 403 `Use new API …/api/v2/docs`.
2. **Working**: `GET https://nhentai.net/api/v2/galleries/<id>` → `{media_id, num_pages, title{english,
   japanese, pretty}, pages:[{number, path, width, height}], tags:[…]}`. Plural `galleries`; singular
   `/api/v2/gallery/<id>` = 404.
3. Image CDN: `https://i.nhentai.net/<page.path>` (mis. `…/galleries/1052945/1.jpg`). `t.nhentai.net`
   mati — jangan dipakai.
4. Kirim `User-Agent` desktop Chrome + `Referer: https://nhentai.net/` di setiap request.
5. Ext beda-beda dalam satu gallery (`.jpg`/`.png`/`.webp`) → selalu ambil ext dari `page.path`.
6. Search: `GET /api/v2/search?query=<q>` → `{result:[{id, english_title, num_pages, tag_ids, …}]}`
   (dipakai untuk memetakan URL nhentai.com/slug → id gallery nhentai.net).
7. Satu gallery = satu doujinshi/manga utuh, **bukan** chapter. Kalau user bilang "chapter", halaman
   adalah unit terdekatnya.
8. Concurrency 6 thread aman; retry 4× + backoff, tolak respons < 1000 byte.
9. `cover.jpg` kadang gagal di curl (TLS/HTTP2) → ambil via `urllib` atau pakai halaman 1 sebagai cover.

## Link nhentai.com (beda situs dari nhentai.net)

Link `nhentai.com/en/comic/<slug>` bukan gallery id: situs itu di belakang Cloudflare (curl 403,
Steel browser berhenti di "Just a moment…") dan bukan sumber pipeline. Jangan buka/tembak nhentai.com —
resolve ke id nhentai.net lalu jalan normal:

1. Ambil kata kunci dari slug (mis. `antyuumosaku-malcorond-meikko-na-syoujo-no-ehon-2-englishscanmtl`).
2. `GET https://nhentai.net/api/v2/search?query=<2–4 kata kunci>` → cocokkan `english_title`
   (slug = `judul-author-…` lowercase, tanda baca dibuang).
3. Verifikasi sebelum download: `GET /api/v2/galleries/<id>` → cek `tags[].slug`. Ada `lolicon` /
   `shotacon` → **tolak**. Tema pemerkosaan / sexual violence (tag `rape`, `drugged`, atau judul yang
   jelas menyebut rape/assault ke orang tidur) → **tolak** juga. Baca judul + tags dulu, jangan
   download dulu baru menolak.

## Verifikasi

- `ls <dir> | wc -l` == `num_pages`; `find <dir> -type f -size -1k` == 0.
- Magic bytes: JPEG `\xff\xd8\xff`, PNG `\x89PNG`, WebP `RIFF`+`WEBP`.
- Lapor: angka + total MB + path absolut (user mau angka dulu).

## Note

- Doc ini satu-satunya sumber untuk nhentai; pipeline lanjutnya ada di `manga-auto-translate`.
- Konten `lolicon`/`shotacon` dan pemerkosaan/sexual violence ditolak — jangan download/translate/
  upload judul dengan tag/tema itu; cukup 1–2 kalimat alasan + tawarkan judul lain.
