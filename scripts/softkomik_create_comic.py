#!/usr/bin/env python3
"""Buat judul komik baru di member.softkomik.co (langkah prasyarat sebelum AI Translate).

Endpoint (dari bundle ComicUploadForm, verified 2026-12):
  POST /api/member/my-komik   (multipart, cookie tokkey)
    title, title_alt, author, tahun, type=manga|manhwa|..., status=Ongoing|Completed,
    lang=id|en, sinopsis, Genre=<koma-dipisah>, invite_member_email="", gambar=<file cover>
Edit komik: PUT /api/member/my-komik/<slug> (payload sama).

Response berisi data komik; slug final = `title_slug` yang dibentuk server (judul + "-bahasa-indonesia").

Usage:
  python3 softkomik_create_comic.py --title "Love and Wise Magic" --alt "Love and Wise Magic 1-3" \
      --author "Yuunagi Show" --genres "Hentai,Doujin" --cover cover.jpg [--year 2026] [--sinopsis "..."]
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import requests

BASE = "https://member.softkomik.co"
ENV = os.path.expanduser("~/.softkomik.env")


def cookie() -> str:
    for line in open(ENV):
        if line.startswith("SOFTKOMIK_COOKIE="):
            return line.split("=", 1)[1].strip()
    sys.exit(f"SOFTKOMIK_COOKIE tidak ada di {ENV}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", required=True)
    ap.add_argument("--alt", default="")
    ap.add_argument("--author", default="")
    ap.add_argument("--year", default="")
    ap.add_argument("--type", default="manga")
    ap.add_argument("--status", default="Ongoing")
    ap.add_argument("--lang", default="id")
    ap.add_argument("--sinopsis", default="")
    ap.add_argument("--genres", default="Hentai,Doujin")
    ap.add_argument("--cover", default="", help="file gambar cover (jpg/png/webp)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    data = {
        "title": args.title, "title_alt": args.alt, "author": args.author, "tahun": args.year,
        "type": args.type, "status": args.status, "lang": args.lang,
        "sinopsis": args.sinopsis, "Genre": args.genres, "invite_member_email": "",
    }
    files = {}
    fh = None
    if args.cover:
        fh = open(args.cover, "rb")
        ext = os.path.splitext(args.cover)[1].lower()
        mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
                ".webp": "image/webp"}.get(ext, "image/jpeg")
        files["gambar"] = (os.path.basename(args.cover), fh, mime)
    else:
        data["gambar"] = ""

    if args.dry_run:
        print(json.dumps({"data": data, "files": list(files)}, ensure_ascii=False))
        return

    r = requests.post(f"{BASE}/api/member/my-komik", data=data, files=files or None,
                      headers={"Cookie": "tokkey=" + cookie(),
                               "Accept": "application/json",
                               "Origin": BASE,
                               "Referer": f"{BASE}/dashboard/my-komik",
                               "User-Agent": "Mozilla/5.0 Chrome/131.0"},
                      timeout=300)
    if fh:
        fh.close()
    print("status:", r.status_code)
    try:
        j = r.json()
        d = j.get("data") or j
        print("slug:", d.get("title_slug") or d.get("slug"))
        print("id:", d.get("_id"))
        print(json.dumps(j, ensure_ascii=False)[:600])
    except Exception:
        print(r.text[:600])


if __name__ == "__main__":
    main()
