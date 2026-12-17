#!/usr/bin/env python3
"""Manga auto-translate pipeline: nhentai download -> Softkomik AI Translate (batch).

Tahap:
  1. DOWNLOAD  nhentai gallery (API v2 + i.nhentai.net)  -> ~/downloads/nhentai/<id>_<slug>/
  2. RESOLVE   comic slug di member.softkomik.co (arg / env / fuzzy-match judul dari /api/member/my-komik)
  3. TRANSLATE POST /api/member/ai-translate/<slug> per halaman (1 credit/halaman) -> <out>/NNN_id.jpg
  4. PACKAGE   zip -0 store ke .cbz + ringkasan

Contoh:
  python3 ~/manga_to_translate.py https://nhentai.net/g/192845/1/
  python3 ~/manga_to_translate.py 192845 --slug toaru-natsu-no-shoujo-no-ehon-bahasa-indonesia
  python3 ~/manga_to_translate.py 192845 --limit 2 --translator deepseek      # uji 2 halaman
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import subprocess
import sys
import urllib.request
import zipfile

HOME = os.path.expanduser("~")
SELF_DIR = os.path.dirname(os.path.abspath(__file__))


def _find(name: str) -> str:
    """Cari script pendamping: sebelahan dulu, lalu ~ , lalu $HERMES_HOME/skills."""
    hh = os.environ.get("HERMES_HOME", os.path.join(HOME, ".hermes"))
    cands = [
        os.path.join(SELF_DIR, name),
        os.path.join(SELF_DIR, "scripts", name),
        os.path.join(HOME, name),
        os.path.join(hh, "skills/media/nhentai-download/scripts", name),
        os.path.join(HOME, ".hermes/skills/media/nhentai-download/scripts", name),
    ]
    for c in cands:
        if os.path.exists(c):
            return c
    return cands[0]


DL = _find("nhentai_dl.py")
TR = _find("softkomik_ai_translate.py")
UPLOAD = _find("softkomik_upload_chapter.py")
ENV = os.path.join(HOME, ".softkomik.env")
OUTROOT = os.path.join(HOME, "downloads/nhentai")
BASE = "https://member.softkomik.co"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def env() -> dict:
    if not os.path.exists(ENV):
        return {}
    return dict(l.split("=", 1) for l in open(ENV).read().splitlines() if "=" in l)


def gallery_id(target: str) -> str:
    import re
    m = re.search(r"/g/(\d+)", target) or re.search(r"^(\d+)$", target.strip())
    if not m:
        sys.exit(f"tidak bisa baca id gallery dari: {target}")
    return m.group(1)


def gallery_title(gid: str) -> str:
    req = urllib.request.Request(f"https://nhentai.net/api/v2/galleries/{gid}",
                                 headers={"User-Agent": UA, "Referer": "https://nhentai.net/"})
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            j = json.loads(r.read().decode())
        t = j.get("title") or {}
        return t.get("english") or t.get("pretty") or t.get("japanese") or gid
    except Exception:
        return gid


def step_download(target: str) -> str:
    print(f"[1/5] download nhentai {gallery_id(target)} …")
    out = subprocess.run([sys.executable, DL, target, "--out", OUTROOT, "--no-cbz"],
                         capture_output=True, text=True)
    if out.returncode != 0:
        sys.exit("download gagal:\n" + out.stdout[-800:] + out.stderr[-800:])
    for line in out.stdout.splitlines():
        if line.startswith("dir=") or line.startswith("id="):
            pass
    folder = None
    for line in out.stdout.splitlines():
        if "dir=" in line:
            folder = line.split("dir=", 1)[1].strip()
    print("      " + (out.stdout.strip().splitlines()[-1] if out.stdout.strip() else "ok"))
    if not folder or not os.path.isdir(folder):
        sys.exit("folder hasil download tidak ketemu: " + str(folder))
    return folder


def komik_list() -> list[dict]:
    import urllib.request
    ck = env().get("SOFTKOMIK_COOKIE", "")
    req = urllib.request.Request(f"{BASE}/api/member/my-komik",
                                 headers={"Cookie": "tokkey=" + ck, "Accept": "application/json",
                                          "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode()).get("data", [])


def _norm(s: str) -> str:
    import re
    s = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", s or "")   # buang [English] [ATF] (malcorond)
    s = re.sub(r"[^a-z0-9]+", " ", s.lower())
    return " ".join(s.split())


def _score(a: str, b: str) -> float:
    na, nb = _norm(a), _norm(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    if na in nb or nb in na:                      # judul gallery vs judul komik (subset)
        return 0.9
    return difflib.SequenceMatcher(None, na, nb).ratio()


def step_resolve_slug(slug_arg: str, title: str) -> str:
    print(f"[2/5] resolve comic slug untuk: {title[:70]}")
    if slug_arg:
        print(f"      pakai --slug: {slug_arg}")
        return slug_arg
    e = env()
    if e.get("SOFTKOMIK_SLUG"):
        print(f"      pakai SOFTKOMIK_SLUG: {e['SOFTKOMIK_SLUG']}")
        return e["SOFTKOMIK_SLUG"]
    comics = komik_list()
    scored = sorted(((_score(title, c.get("title", "")), c) for c in comics),
                    key=lambda x: x[0], reverse=True)[:3]
    if not scored:
        sys.exit("tidak ada komik di akun; buka dashboard dan buat komiknya dulu")
    ratio, top = scored[0]
    print("      kandidat:")
    for r, c in scored:
        print(f"        {r:.2f}  {c.get('title_slug')}  ({str(c.get('title'))[:45]})")
    if ratio < 0.6:
        sys.exit(f"match terbaik cuma {ratio:.2f} — sebutkan --slug manual")
    print(f"      dipilih: {top['title_slug']} ({ratio:.2f})")
    return top["title_slug"]


def step_translate(folder: str, slug: str, outdir: str, args) -> None:
    print(f"[3/5] auto translate {(args.limit or 'semua')} halaman -> {outdir}")
    cmd = [sys.executable, TR, "--dir", folder, "--slug", slug, "--out", outdir,
           "--translator", args.translator, "--workers", str(args.workers)]
    if args.limit:
        cmd += ["--limit", str(args.limit)]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for line in p.stdout:  # type: ignore[union-attr]
        print("      " + line.rstrip())
    if p.wait() != 0:
        sys.exit("translate gagal (lihat log di atas)")


def step_package(outdir: str) -> None:
    print("[4/5] package cbz")
    imgs = sorted(f for f in os.listdir(outdir) if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")))
    if not imgs:
        sys.exit("tidak ada hasil translate untuk dipaket")
    cbz = outdir.rstrip("/") + "_translated.cbz"
    with zipfile.ZipFile(cbz, "w", zipfile.ZIP_STORED) as z:
        for f in imgs:
            z.write(os.path.join(outdir, f), f)
    print(f"      {cbz} ({os.path.getsize(cbz)/1048576:.1f} MB, {len(imgs)} halaman)")


def choose_upload_mode(requested: bool | None) -> bool:
    if requested is not None:
        return requested
    if not sys.stdin.isatty():
        print("      non-interactive: simpan lokal tanpa upload")
        return False

    while True:
        try:
            answer = input("Upload hasil ke Softkomik sekarang? [u]pload / [s]impan lokal (default s): ")
        except EOFError:
            print("\n      input ditutup: simpan lokal tanpa upload")
            return False
        answer = answer.strip().casefold()
        if answer in ("", "s", "simpan", "save"):
            return False
        if answer in ("u", "upload"):
            return True
        print("      pilih 'u' untuk upload atau 's' untuk simpan lokal")


def komik_detail(slug: str) -> dict:
    import urllib.request
    ck = env().get("SOFTKOMIK_COOKIE", "")
    req = urllib.request.Request(f"{BASE}/api/member/my-komik/{slug}",
                                 headers={"Cookie": "tokkey=" + ck, "Accept": "application/json",
                                          "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        j = json.loads(r.read().decode())
    d = j.get("data", {}) or {}
    d["chapter_list"] = j.get("chapters") or []          # list chapter ada di root, bukan di data
    return d


def step_upload(outdir: str, slug: str, chapter: str, note: str, do_verify: bool = True) -> None:
    detail = komik_detail(slug)
    title = detail.get("title") or slug
    if not chapter:
        nums = []
        for ch in detail.get("chapter_list", []):
            try:
                nums.append(float(str(ch.get("chapter")).split("-")[0]))
            except (TypeError, ValueError):
                pass
        chapter = str(int(max(nums)) + 1) if nums else "1"
    print(f"[5/5] upload chapter {chapter} -> {slug} ({title})")
    cmd = [sys.executable, UPLOAD,
           "--dir", outdir, "--slug", slug, "--title", title, "--chapter", chapter]
    if note:
        cmd += ["--note", note]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    job_id = None
    for line in p.stdout:  # type: ignore[union-attr]
        print("      " + line.rstrip()[:300])
        if '"job_id"' in line and job_id is None:
            import re as _re
            m = _re.search(r'"job_id"\s*:\s*"([a-f0-9]+)"', line)
            job_id = m.group(1) if m else None
    p.wait()
    if not do_verify:
        return
    import time
    import urllib.request
    ck = env().get("SOFTKOMIK_COOKIE", "")
    hdrs = {"Cookie": "tokkey=" + ck, "Accept": "application/json", "User-Agent": UA}
    for _ in range(40):  # max ~10 menit
        time.sleep(15)
        try:
            req = urllib.request.Request(f"{BASE}/api/member/chapter-upload-jobs", headers=hdrs)
            with urllib.request.urlopen(req, timeout=60) as r:
                jobs = json.loads(r.read().decode()).get("data", [])
        except Exception:
            jobs = []
        mine = [j for j in jobs if job_id and j.get("job_id") == job_id]
        st = mine[0].get("status") if mine else "done"
        print(f"      job {job_id}: {st}")
        if mine and st == "failed":
            print("      error: " + str(mine[0].get("error_message"))[:200])
        if not mine or st in ("completed", "failed"):
            break
    d = komik_detail(slug)
    print(f"      komik: chapters={d.get('chapters')} latest={d.get('latest_chapter')}")
    for ch in d.get("chapter_list", []):
        print(f"      chapter {ch.get('chapter')} | files={len(ch.get('imageSrc') or [])} | id={ch.get('_id')}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("target", help="URL / ID nhentai")
    ap.add_argument("--slug", default="", help="comic slug softkomik (kalau kosong: auto-match judul)")
    ap.add_argument("--out", default="", help="folder output translate (default <dir>_id)")
    ap.add_argument("--translator", default="deepseek",
                    choices=["deepseek", "gpt-5.6-luna", "gemini-3.1-flash-lite", "grok-4.20"])
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--limit", type=int, default=0, help="batasi N halaman (buat uji)")
    ap.add_argument("--no-package", action="store_true")
    upload_group = ap.add_mutually_exclusive_group()
    upload_group.add_argument("--upload", dest="upload", action="store_true",
                              help="langsung upload setelah translate (tanpa prompt)")
    upload_group.add_argument("--no-upload", dest="upload", action="store_false",
                              help="simpan hasil lokal, jangan upload")
    ap.set_defaults(upload=None)
    ap.add_argument("--chapter", default="", help="nomor chapter (default: lanjut dari chapter terakhir)")
    ap.add_argument("--note", default="", help="translator_note di chapter")
    args = ap.parse_args()

    if not os.path.exists(ENV):
        sys.exit(f"sesi softkomik belum ada: buat {ENV} (SOFTKOMIK_COOKIE=...)")

    gid = gallery_id(args.target)
    title = gallery_title(gid)
    folder = step_download(args.target)
    slug = step_resolve_slug(args.slug, title)
    outdir = args.out or (folder.rstrip("/") + "_id")
    os.makedirs(outdir, exist_ok=True)
    step_translate(folder, slug, outdir, args)
    if not args.no_package:
        step_package(outdir)
    if choose_upload_mode(args.upload):
        note = args.note or ""
        step_upload(outdir, slug, args.chapter, note)
    else:
        print(f"      disimpan lokal: {outdir}")
    print(f"\nselesai.\n  sumber : {folder}\n  hasil  : {outdir}\n  slug   : {slug}")


if __name__ == "__main__":
    main()
