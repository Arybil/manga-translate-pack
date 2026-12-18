#!/usr/bin/env python3
"""Standalone mangafire.to chapter downloader via Chrome DevTools Protocol.

Reader = swiper paged; tiap slide bisa 1 atau 2 halaman (spread). Gambar lazy-load
saat slide dikunjungi; src img ada di img.reader-page__image[alt="Page N"].

Usage:
  python3 mangafire_cdp.py "<chapter-url atau slug>" --out <dir> [--cdp http://127.0.0.1:9222]

Output: <out>/001.jpg, 002.jpg, ... + satu baris JSON di akhir stdout:
  {"ok": true, "slug": "...", "pages": 27, "files": 27, "mb": 7.1}
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time

from comix_cdp import CDPTab

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/145.0.0.0 Safari/537.36")


def wait_ready(tab: CDPTab, timeout: float = 60.0) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            r = tab.js(
                "JSON.stringify({rs: document.readyState, sw: !!document.querySelector('.swiper'), "
                "segs: document.querySelectorAll('.reader-progress__segment').length})")
            d = json.loads(r)
            if d["rs"] == "complete" and d["sw"] and d["segs"] > 0:
                return True
        except Exception:
            pass
        time.sleep(1.5)
    return False


def collect(tab: CDPTab) -> dict:
    """Slide lewat swiper, kumpulkan alt -> src. Return {total, pages:{n:src}}."""
    st = json.loads(tab.js(
        "JSON.stringify({slides: document.querySelectorAll('.swiper-slide').length, "
        "segs: document.querySelectorAll('.reader-progress__segment').length})"))
    total = int(st["segs"])
    n_slides = int(st["slides"])
    pages: dict[int, str] = {}

    for i in range(n_slides):
        try:
            tab.js(f"document.querySelector('.swiper').swiper.slideTo({i}, 0); 1", await_promise=False)
        except Exception:
            pass
        time.sleep(0.75)
        try:
            arr = json.loads(tab.js(
                f"(() => {{ const s = document.querySelectorAll('.swiper-slide')[{i}];"
                " return JSON.stringify([...s.querySelectorAll('img')].map(im => (im.alt||'') + '||' + (im.getAttribute('src')||''))); })()"))
            for it in arr:
                alt, src = it.split("||", 1)
                m = re.match(r"Page (\d+)", alt)
                if m and src:
                    pages.setdefault(int(m.group(1)), src)
        except Exception:
            pass

    # kalau belum lengkap, ulang sekali dengan jeda lebih lama
    if len(pages) < total:
        for i in range(n_slides):
            try:
                tab.js(f"document.querySelector('.swiper').swiper.slideTo({i}, 0); 1", await_promise=False)
            except Exception:
                pass
            time.sleep(1.0)
            try:
                arr = json.loads(tab.js(
                    f"(() => {{ const s = document.querySelectorAll('.swiper-slide')[{i}];"
                    " return JSON.stringify([...s.querySelectorAll('img')].map(im => (im.alt||'') + '||' + (im.getAttribute('src')||''))); })()"))
                for it in arr:
                    alt, src = it.split("||", 1)
                    m = re.match(r"Page (\d+)", alt)
                    if m and src:
                        pages.setdefault(int(m.group(1)), src)
            except Exception:
                pass
    return {"total": total, "pages": pages}


def download(pages: dict[int, str], out: str) -> tuple[int, int]:
    os.makedirs(out, exist_ok=True)
    ok = 0
    bad = 0
    for n in sorted(pages):
        src = pages[n]
        dst = os.path.join(out, f"{n:03d}.jpg")
        if os.path.exists(dst) and os.path.getsize(dst) > 1000:
            ok += 1
            continue
        good = False
        for _ in range(2):
            r = subprocess.run(
                ["curl", "-s", "-L", "--max-time", "60", "-o", dst, "-w", "%{http_code}",
                 "-H", "Referer: https://mangafire.to/", "-A", UA, src],
                capture_output=True, text=True)
            if r.stdout.strip() == "200" and os.path.exists(dst) and os.path.getsize(dst) > 1000:
                good = True
                break
            time.sleep(1)
        if good:
            ok += 1
        else:
            bad += 1
            if os.path.exists(dst):
                os.remove(dst)
    return ok, bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("chapter", help="URL chapter mangafire atau chapter slug")
    ap.add_argument("--out", required=True)
    ap.add_argument("--cdp", default="http://127.0.0.1:9222")
    a = ap.parse_args()

    if a.chapter.startswith("http"):
        url = a.chapter
    else:
        url = f"https://mangafire.to/title/2oolq-senritsu-no-majutsushi-to-goteijuuu/chapter/{a.chapter}"
    slug = url.rstrip("/").split("/")[-1]

    tab = CDPTab(a.cdp, "about:blank")
    try:
        tab.goto(url, wait=3.0)
        if not wait_ready(tab, 60):
            print(json.dumps({"ok": False, "slug": slug, "error": "reader not ready"}))
            return 1
        time.sleep(1.0)
        c = collect(tab)
        total, pages = c["total"], c["pages"]
        if not pages:
            print(json.dumps({"ok": False, "slug": slug, "error": "no pages found", "total": total}))
            return 1
        ok, bad = download(pages, a.out)
        size = sum(os.path.getsize(os.path.join(a.out, f)) for f in os.listdir(a.out)
                   if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")))
        print(json.dumps({"ok": bad == 0 and ok == total, "slug": slug, "pages": total,
                          "files": ok, "bad": bad, "mb": round(size / 1048576, 1)}))
        return 0 if (bad == 0 and ok == total) else 1
    finally:
        tab.close()


if __name__ == "__main__":
    raise SystemExit(main())
