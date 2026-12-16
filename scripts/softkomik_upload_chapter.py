#!/usr/bin/env python3
"""Upload chapter (zip hasil AI Translate) ke Softkomik member.

Flow (reverse-engineered dari bundle AI Translate, verified 2026-12):
  POST https://v2.softkomik.org/member/add-chapter      (multipart/form-data)
    Authorization: <cookie tokkey, sudah termasuk prefix "Bearer ">
    title          = judul komik
    title_slug     = slug komik (yang dipakai di URL /dashboard/my-komik/<slug>)
    chapter        = nomor chapter (wajib)
    translator_note= opsional
    upload_type    = background   (job diproses di server, bukan upload sinkron)
    file           = <slug>-translated.zip

  Isi zip: gambar urut nama `softkomik-0001.jpg` (4 digit, padStart 4) — itu format
  yang dipakai tombol "Upload Chapter" di editor AI Translate.
  Cek status: GET /api/member/chapter-upload-jobs (cookie auth) atau
  POST /api/member/chapter-upload-jobs/<job_id> untuk menarik hasil job.

Usage:
  python3 softkomik_upload_chapter.py --dir ~/downloads/nhentai/192845_id \
      --slug toaru-natsu-no-shoujo-no-ehon-bahasa-indonesia \
      --title "Toaru Natsu no Shoujo no Ehon" --chapter 1 [--note "..."] [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import zipfile

import requests

BASE = "https://member.softkomik.co"
UPLOAD = "https://v2.softkomik.org/member/add-chapter"
JOBS = f"{BASE}/api/member/chapter-upload-jobs"
ENV = os.path.expanduser("~/.softkomik.env")
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp", ".avif")


def load_cookie() -> str:
    for line in open(ENV):
        if line.startswith("SOFTKOMIK_COOKIE="):
            return line.split("=", 1)[1].strip()
    sys.exit(f"SOFTKOMIK_COOKIE tidak ada di {ENV}")


def build_zip(src_dir: str, slug: str) -> str:
    pages = sorted(f for f in os.listdir(src_dir) if f.lower().endswith(IMG_EXT))
    if not pages:
        sys.exit(f"tidak ada gambar di {src_dir}")
    tmp = os.path.join(tempfile.gettempdir(), f"{slug}-translated.zip")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:
        for i, name in enumerate(pages, 1):
            ext = os.path.splitext(name)[1].lower()
            z.write(os.path.join(src_dir, name), f"softkomik-{i:04d}{ext}")
    print(f"zip: {tmp} ({os.path.getsize(tmp)/1048576:.1f} MB, {len(pages)} halaman)")
    return tmp


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True, help="folder gambar hasil translate")
    ap.add_argument("--slug", required=True, help="slug komik di member.softkomik.co")
    ap.add_argument("--title", required=True, help="judul komik (field title)")
    ap.add_argument("--chapter", required=True, help="nomor chapter")
    ap.add_argument("--note", default="", help="translator_note")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cookie = load_cookie()
    zp = build_zip(args.dir, args.slug)
    if args.dry_run:
        with zipfile.ZipFile(zp) as z:
            print("isi zip:", z.namelist()[:3], "...", z.namelist()[-1:])
        return

    data = {
        "title": args.title,
        "title_slug": args.slug,
        "chapter": args.chapter,
        "translator_note": args.note,
        "upload_type": "background",
    }
    if not args.note:
        data.pop("translator_note")            # default: tanpa catatan translator
    with open(zp, "rb") as fh:
        r = requests.post(
            UPLOAD, data=data,
            files={"file": (os.path.basename(zp), fh, "application/zip")},
            headers={
                "Authorization": cookie,
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                              "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
                "Origin": "https://member.softkomik.co",
                "Referer": f"{BASE}/dashboard/my-komik/{args.slug}",
                "Accept": "application/json",
            },
            timeout=600,
        )
    print("POST status:", r.status_code)
    try:
        print("resp:", json.dumps(r.json(), ensure_ascii=False)[:800])
    except Exception:
        print("resp:", r.text[:800])

    j = requests.get(JOBS, headers={"Cookie": "tokkey=" + cookie,
                                    "User-Agent": "Mozilla/5.0 Chrome/131.0",
                                    "Accept": "application/json"}, timeout=60)
    print("jobs status:", j.status_code)
    try:
        print("jobs:", json.dumps(j.json(), ensure_ascii=False)[:1200])
    except Exception:
        print("jobs:", j.text[:600])


if __name__ == "__main__":
    main()
