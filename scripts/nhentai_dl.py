#!/usr/bin/env python3
"""Download every page of an nhentai gallery + package a CBZ.

Usage:
    python3 nhentai_dl.py 192845
    python3 nhentai_dl.py https://nhentai.net/g/192845/1/
    python3 nhentai_dl.py 192845 --out ~/downloads/nhentai --workers 6 --no-cbz
"""
import argparse
import concurrent.futures
import json
import os
import re
import sys
import time
import urllib.request
import zipfile

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0 Safari/537.36"
)
HDRS = {"User-Agent": UA, "Referer": "https://nhentai.net/"}
API = "https://nhentai.net/api/v2/galleries/{id}"
IMG = "https://i.nhentai.net/{path}"


def gallery_id(token: str) -> str:
    m = re.search(r"/g/(\d+)", token) or re.search(r"^(\d+)$", token.strip())
    if not m:
        sys.exit(f"cannot parse gallery id from: {token}")
    return m.group(1)


def fetch(url: str, timeout: int = 45, tries: int = 4) -> bytes:
    last = ""
    for a in range(tries):
        try:
            req = urllib.request.Request(url, headers=HDRS)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as exc:  # noqa: BLE001 - retry any transport error
            last = str(exc)
            time.sleep(1.5 * (a + 1))
    raise RuntimeError(f"{url} failed after {tries} tries: {last}")


def slugify(s: str, limit: int = 70) -> str:
    s = re.sub(r"[^A-Za-z0-9 ._-]", "", s or "").strip().replace(" ", "_")
    s = re.sub(r"_+", "_", s)
    return (s[:limit].strip("._") or "gallery")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("target", help="gallery id or nhentai URL")
    ap.add_argument("--out", default=os.path.expanduser("~/downloads/nhentai"))
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--no-cbz", action="store_true")
    args = ap.parse_args()

    gid = gallery_id(args.target)
    ga = json.loads(fetch(API.format(id=gid)).decode())
    tags = ga.get("tags") or []
    blocked_tags = {
        tag.get("name", "").casefold()
        for tag in tags
        if isinstance(tag, dict) and isinstance(tag.get("name"), str)
    } & {"lolicon", "shotacon"}
    if blocked_tags:
        sys.exit(
            "gallery has unsupported tag(s): " + ", ".join(sorted(blocked_tags))
        )

    title = ga.get("title") or {}
    slug = slugify(title.get("pretty") or title.get("english") or gid)
    pages = ga.get("pages") or []
    if not pages:
        sys.exit("API returned no pages (gallery may be hidden/removed)")

    name = f"{gid}_{slug}"
    outdir = os.path.join(os.path.expanduser(args.out), name)
    os.makedirs(outdir, exist_ok=True)
    print(title.get("english") or title.get("japanese") or name)
    print(f"id={gid} media_id={ga.get('media_id')} pages={len(pages)} dir={outdir}")

    def get(page):
        ext = page["path"].rsplit(".", 1)[-1]
        fn = os.path.join(outdir, f"{page['number']:03d}.{ext}")
        if os.path.exists(fn) and os.path.getsize(fn) > 1000:
            return page["number"], os.path.getsize(fn), "skip"
        data = fetch(IMG.format(path=page["path"]))
        if len(data) < 1000:
            return page["number"], 0, "FAIL tiny"
        with open(fn, "wb") as fh:
            fh.write(data)
        return page["number"], len(data), "ok"

    with concurrent.futures.ThreadPoolExecutor(args.workers) as ex:
        results = sorted(ex.map(get, pages))

    ok = [r for r in results if r[1] > 0]
    fails = [r for r in results if r[1] == 0]
    total = sum(r[1] for r in results)
    print(f"ok={len(ok)}/{len(pages)} total={total / 1048576:.1f} MB fails={fails}")

    files = sorted(os.listdir(outdir))
    bad = []
    for fn in files:
        with open(os.path.join(outdir, fn), "rb") as fh:
            head = fh.read(12)
        is_jpeg = head[:3] == b"\xff\xd8\xff"
        is_png = head[:4] == b"\x89PNG"
        is_webp = head[:4] == b"RIFF" and head[8:12] == b"WEBP"
        if not (is_jpeg or is_png or is_webp):
            bad.append(fn)
    if bad:
        print(f"WARN non-image files: {bad}")

    if not args.no_cbz and not fails:
        cbz = os.path.join(os.path.dirname(outdir), name + ".cbz")
        with zipfile.ZipFile(cbz, "w", zipfile.ZIP_STORED) as z:
            for fn in files:
                z.write(os.path.join(outdir, fn), fn)
        print(f"cbz={cbz} ({os.path.getsize(cbz) / 1048576:.1f} MB)")
    if fails:
        sys.exit(1)


if __name__ == "__main__":
    main()
