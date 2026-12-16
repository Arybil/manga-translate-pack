#!/usr/bin/env python3
"""Auto-translate manga pages via Softkomik AI Translate (member.softkomik.co).

Flow (reverse-engineered, verified 2026-12):
  1. Login  POST /api/login {email,password} -> {token,user}
     session cookie: tokkey = "Bearer <token>"   (max-age 31104000, samesite lax)
  2. Translate 1 page  POST /api/member/ai-translate/<comic_slug>   (multipart/form-data)
       file=<image bytes>            (JPEG/PNG/WebP/AVIF, AVIF auto-converted)
       translator=deepseek|gpt-5.6-luna|gemini-3.1-flash-lite|grok-4.20
       target_lang=id|en
       font=wildwords                (font id; default wildwords)
       text_align=auto|left|center|right
       bubbles_only=false  stroke_disabled=false  min_font_size=12
       custom_prompt=<optional>      context=<optional, <=10k chars, prev page text>
     -> 200 {image: dataURL, inpainted: dataURL, text:[{x,y,w,h,text,originalText,...}],
             metadata, aiTranslateCreditUsed, credits, success}
  3. Batch = page loop. "Translate all" in the UI is literally this loop, 1 request/page.
  4. Optional publish: https://v2.softkomik.org/member/add-chapter (upload chapter ke komik).

Usage:
  python3 softkomik_ai_translate.py --dir ~/downloads/nhentai/<gallery> \
      --slug <komik-slug> --out ~/downloads/nhentai/<gallery>_id [--limit N] [--workers 2]
"""
from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests

BASE = "https://member.softkomik.co"
ENV = os.path.expanduser("~/.softkomik.env")

TRANSLATORS = ["deepseek", "gpt-5.6-luna", "gemini-3.1-flash-lite", "grok-4.20"]
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp", ".avif")


def load_env() -> dict:
    out = {}
    if os.path.exists(ENV):
        for line in open(ENV):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    return out


def login(email: str, password: str) -> str:
    r = requests.post(f"{BASE}/api/login", json={"email": email, "password": password}, timeout=30)
    r.raise_for_status()
    j = r.json()
    return "Bearer " + j["token"]


def session(cookie: str) -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "Cookie": "tokkey=" + cookie,
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
        "Origin": BASE,
        "Referer": f"{BASE}/dashboard",
        "Accept": "application/json",
    })
    return s


def decode_data_url(s: str) -> bytes:
    if s.startswith("data:"):
        s = s.split(",", 1)[1]
    return base64.b64decode(s)


def data_url_ext(s: str, default: str = ".jpg") -> str:
    """Ekstensi hasil ikut mime di data URL (webp in -> webp out, bukan jpg)."""
    m = re.match(r"data:image/([a-zA-Z0-9.+-]+)", s or "")
    if not m:
        return default
    sub = m.group(1).lower()
    if sub == "jpeg":
        return ".jpg"
    if sub in ("png", "webp", "avif"):
        return "." + sub
    return default


def translate_page(s: requests.Session, slug: str, path: str, *,
                   translator: str, target_lang: str, font: str, text_align: str,
                   min_font_size: str, context: str, prompt: str,
                   bubbles_only: bool = False, stroke_disabled: bool = False,
                   tries: int = 3) -> dict:
    ext = os.path.splitext(path)[1].lower()
    if ext not in IMG_EXT:
        return {"ok": False, "error": f"unsupported ext {ext}"}
    mime = mimetypes.guess_type(path)[0] or "image/jpeg"
    data = {
        "translator": translator, "target_lang": target_lang, "font": font,
        "text_align": text_align, "bubbles_only": str(bubbles_only).lower(),
        "stroke_disabled": str(stroke_disabled).lower(), "min_font_size": min_font_size,
    }
    if prompt.strip():
        data["custom_prompt"] = prompt.strip()
    if context:
        data["context"] = context[:10000]
    last = ""
    for attempt in range(tries):
        try:
            with open(path, "rb") as fh:
                r = s.post(f"{BASE}/api/member/ai-translate/{slug}",
                           files={"file": (os.path.basename(path), fh, mime)},
                           data=data, timeout=300)
            if r.status_code == 200:
                j = r.json()
                if j.get("success") is False or not j.get("image"):
                    raise RuntimeError(j.get("message", "no image in response"))
                return {"ok": True, "json": j}
            last = f"HTTP {r.status_code}: {r.text[:200]}"
        except Exception as exc:  # noqa: BLE001
            last = str(exc)[:300]
        time.sleep(2 + attempt * 3)
    return {"ok": False, "error": last}


def main() -> None:
    env = load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True, help="folder berisi halaman manga")
    ap.add_argument("--slug", default=env.get("SOFTKOMIK_SLUG", ""), help="comic slug softkomik")
    ap.add_argument("--out", default="", help="folder output (default: <dir>_id)")
    ap.add_argument("--translator", default="deepseek", choices=TRANSLATORS)
    ap.add_argument("--target-lang", default="id", choices=["id", "en"])
    ap.add_argument("--font", default="wildwords")
    ap.add_argument("--text-align", default="auto", choices=["auto", "left", "center", "right"])
    ap.add_argument("--min-font-size", default="12")
    ap.add_argument("--prompt", default="")
    ap.add_argument("--context", default="", help="konteks manual (kalau kosong: teks halaman sebelumnya)")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--force", action="store_true", help="translate ulang walau hasil sudah ada")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--email", default=env.get("SOFTKOMIK_EMAIL", ""))
    ap.add_argument("--password", default=os.environ.get("SOFTKOMIK_PASSWORD", ""))
    args = ap.parse_args()

    if not args.slug:
        sys.exit("--slug wajib (atau SOFTKOMIK_SLUG di ~/.softkomik.env)")

    cookie = env.get("SOFTKOMIK_COOKIE", "")
    if not cookie and args.email and args.password:
        cookie = login(args.email, args.password)
    if not cookie:
        sys.exit("tidak ada sesi: isi SOFTKOMIK_COOKIE di ~/.softkomik.env atau pakai --password")

    outdir = args.out or args.dir.rstrip("/") + "_id"
    os.makedirs(outdir, exist_ok=True)

    pages = sorted(f for f in os.listdir(args.dir) if f.lower().endswith(IMG_EXT))
    if args.limit:
        pages = pages[: args.limit]
    print(f"pages={len(pages)} slug={args.slug} out={outdir} translator={args.translator}")

    s = session(cookie)
    meta_path = os.path.join(outdir, "translate.jsonl")
    meta = open(meta_path, "a", encoding="utf-8")
    stats = {"ok": 0, "fail": 0, "credits_used": 0.0}
    ctx = args.context

    def work(name: str) -> tuple[str, dict]:
        stem = os.path.splitext(name)[0]
        existing = [os.path.join(outdir, stem + "_id" + e) for e in (".jpg", ".webp", ".png", ".avif")]
        hit = [p for p in existing if os.path.exists(p) and os.path.getsize(p) > 1000]
        if hit and not args.force:
            return name, {"ok": True, "skip": True, "json": {"text": [], "credits": None,
                                                             "aiTranslateCreditUsed": 0}}
        return name, translate_page(s, args.slug, os.path.join(args.dir, name),
                                   translator=args.translator, target_lang=args.target_lang,
                                   font=args.font, text_align=args.text_align,
                                   min_font_size=args.min_font_size, context=ctx,
                                   prompt=args.prompt)

    with ThreadPoolExecutor(args.workers) as ex:
        for i, (name, res) in enumerate(ex.map(work, pages), 1):
            if res["ok"]:
                j = res["json"]
                if res.get("skip"):
                    print(f"[{i}/{len(pages)}] {name} skip (sudah ada)")
                    continue
                ext = data_url_ext(j["image"])
                dst = os.path.join(outdir, os.path.splitext(name)[0] + "_id" + ext)
                with open(dst, "wb") as fh:
                    fh.write(decode_data_url(j["image"]))
                used = float(j.get("aiTranslateCreditUsed") or 0)
                stats["ok"] += 1
                stats["credits_used"] += used
                meta.write(json.dumps({
                    "src": name, "out": os.path.basename(dst),
                    "credits_used": used, "credits_left": j.get("credits"),
                    "text": j.get("text", []),
                }, ensure_ascii=False) + "\n")
                texts = [t.get("text", "").replace("\n", " ") for t in j.get("text", [])]
                if not args.context and texts:
                    ctx = " | ".join(texts)[:10000]
                print(f"[{i}/{len(pages)}] {name} -> {os.path.basename(dst)} "
                      f"({len(j.get('text', []))} teks, credit {used:g}, sisa {j.get('credits')})")
            else:
                stats["fail"] += 1
                print(f"[{i}/{len(pages)}] {name} FAIL {res['error']}")
            meta.flush()

    meta.close()
    print(f"selesai: ok={stats['ok']} fail={stats['fail']} credit_terpakai={stats['credits_used']:g}")
    print(f"hasil: {outdir}")
    print(f"log:   {meta_path}")
    if stats["fail"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
