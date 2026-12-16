---
name: softkomik-ai-translate
description: "Use when translating manga pages via Softkomik AI."
version: 2.0.0
author: "Hermes (HUMANISTYZERO)"
license: MIT
metadata:
  hermes:
    tags: [softkomik, ai-translate, manga, ocr, batch, upload]
    related_skills: [manga-auto-translate, nhentai-download]
---

# Softkomik AI Translate — batch translate + upload chapter

## When to Use

Translate a page folder into Indonesian using Softkomik's AI (`member.softkomik.co`), or upload the
result as a chapter. Deliverable = `<out>/NNN_id.<ext>` + `translate.jsonl`, chapter live.

## Translate

```bash
python3 scripts/softkomik_ai_translate.py \
  --dir ~/downloads/comix/<cid> --slug <komik-slug> \
  --out ~/downloads/comix/<cid>_id --translator deepseek --workers 4
# opsi: --limit N (uji), --force (render ulang), --prompt "…", --context "…",
#       --target-lang id|en, --font wildwords, --min-font-size 12
```

Sesi dari `~/.softkomik.env` (`SOFTKOMIK_COOKIE=tokkey value apa adanya`, sudah termasuk `Bearer `),
atau login ulang via `--email/--password` (env `SOFTKOMIK_PASSWORD`).

## Upload chapter

```bash
python3 scripts/softkomik_upload_chapter.py --dir <folder_hasil> \
  --slug <komik-slug> --title "<judul komik>" --chapter <n> [--note ""] [--dry-run]
```

Zip dibentuk otomatis: `softkomik-0001.<ext>` (4 digit, urut nama), `upload_type=background`.
Balasan `202 {job_id, status:"queued"}` → poll `GET /api/member/chapter-upload-jobs` sampai
`completed` (atau chapter muncul di detail komik), lalu buktikan via
`GET /api/member/my-komik/<slug>` (`chapters`, `latest_chapter`, `imageSrc[]`).

## API (verified 2026-12)

| Fungsi | Endpoint |
|---|---|
| login | `POST /api/login {email,password}` → `{token,user}`; cookie `tokkey=Bearer <token>` (max-age 31104000) |
| daftar komik | `GET /api/member/my-komik` (pagination `?page=N`) |
| detail komik + chapter | `GET /api/member/my-komik/<slug>` → list chapter di **root** `chapters[]`; `data.chapters` cuma angka |
| translate 1 halaman | `POST /api/member/ai-translate/<slug>` multipart, field `file` |
| bikin komik | `POST /api/member/my-komik` multipart (`gambar`=cover) → 201 + `title_slug` |
| upload chapter | `POST https://v2.softkomik.org/member/add-chapter` (`upload_type=background`) |
| status job | `GET /api/member/chapter-upload-jobs` |
| jobs yang hidup | `/api/member/dashboard`, `/api/member/balance`, `/api/member/settings` (`/profile` & `/me` = 404) |

Field translate: `file` (wajib; JPEG/PNG/WebP/AVIF), `translator` (`deepseek` · `gpt-5.6-luna` ·
`gemini-3.1-flash-lite` · `grok-4.20`), `target_lang` (`id`/`en`), `font` (`wildwords`), `text_align`,
`bubbles_only`, `stroke_disabled`, `min_font_size` (12), `custom_prompt`, `context` (≤10k char, teks
halaman sebelumnya untuk konsistensi istilah).

Respons 200: `{image, inpainted, text:[{x,y,width,height,text,originalText,font,fillColor,
strokeColor,textAlign,…}], metadata, aiTranslateCreditUsed, credits, success, komik}`.

- "Translate all" di UI = loop 1 request/halaman; tidak ada batch endpoint.
- Biaya **1 AI credit/halaman** dari pool `credits` (≈200k), bukan saldo USD.
- Hasil disimpan `<stem>_id.<ext>` — **ext ikut mime data URL** (`data:image/webp` → `.webp`).
- Slug wajib milik akun; slug karangan → `404 {"message":"Komik tidak ditemukan"}`.
- Komik baru masuk status REVIEW; chapter tetap tampil di dashboard member.

## Pitfalls

1. Field request = `file`, bukan `image` (`image` → 500).
2. Login form tidak hydrated (submit native = GET) → pakai `POST /api/login`.
3. Upload file ke UI editor via CDP tidak memicu React state — pakai API langsung.
4. **Job bisa `gone` dari list jobs** (list dipotong server) padahal chapter sudah masuk → verifikasi
   lewat detail komik, jangan ulang upload (bisa dobel chapter).
5. Halaman tinggi dipecah server jadi `-part-0001/-part-0002` + banner `99999.webp` (N → ~2N file).
6. `--note` default kosong; `translator_note` jangan dikirim kalau kosong.

## Verifikasi

- Jumlah `*_id.<ext>` == halaman sumber; magic bytes sesuai ext; `translate.jsonl` 1 baris/halaman.
- `selesai: ok=N fail=0 credit_terpakai=N`; credits turun N.
- Chapter baru ada di root `chapters[]` dengan `imageSrc` terisi; `latest_chapter` sesuai.
