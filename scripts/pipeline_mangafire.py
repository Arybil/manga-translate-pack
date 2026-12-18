#!/usr/bin/env python3
"""Pipeline mangafire: download (CDP) -> translate (Softkomik AI) -> cbz -> upload -> poll.

Usage: python3 pipeline_mangafire.py <pairs_file> <softkomik_slug> <title> <log_file>
pairs_file lines: "<chapter_slug> <chapter_number>"
"""
import json, os, re, subprocess, sys, time, urllib.request

HOME = os.path.expanduser("~")
PAIRS_FILE, SLUG, TITLE, LOG = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
PAIRS = [l.split() for l in open(PAIRS_FILE) if l.strip()]


def envload():
    e = {}
    for l in open(f"{HOME}/.softkomik.env"):
        l = l.strip()
        if "=" in l and not l.startswith("#"):
            k, v = l.split("=", 1)
            e[k] = v.strip('"')
    return e


CK = envload()["SOFTKOMIK_COOKIE"]
H = {"Cookie": "tokkey=" + CK, "User-Agent": "Mozilla/5.0", "Accept": "application/json"}


def log(msg):
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def run(cmd, timeout=3600):
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def chapter_exists(ch):
    try:
        d = json.loads(urllib.request.urlopen(urllib.request.Request(
            f"https://member.softkomik.co/api/member/my-komik/{SLUG}", headers=H), timeout=30).read())
        for c in (d.get("chapters") or []):
            if str(c.get("chapter", "")).lstrip("0") == str(ch).lstrip("0") and c.get("imageSrc"):
                return True
    except Exception as e:
        log(f"detail err {e}")
    return False


def poll_job(jid, ch, timeout=1800):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            d = json.loads(urllib.request.urlopen(urllib.request.Request(
                "https://member.softkomik.co/api/member/chapter-upload-jobs", headers=H), timeout=30).read())
            j = [x for x in (d.get("data") or []) if x.get("job_id") == jid]
            if not j:
                return ("completed", "job gone; chapter verified") if chapter_exists(ch) else ("gone", "")
            if j[0]["status"] in ("completed", "failed"):
                return j[0]["status"], j[0].get("error_message") or ""
        except Exception as e:
            log(f"poll err {e}")
        time.sleep(10)
    return "timeout", ""


open(LOG, "w").close()
log(f"=== START mangafire pipeline ({len(PAIRS)} chapters) slug={SLUG} ===")
total = 0
for cslug, ch in PAIRS:
    d = f"{HOME}/downloads/mangafire/{cslug}"
    out = d + "_id"
    log(f"--- ch{ch} slug={cslug}: download...")
    rc, o = run(f"cd {HOME} && python3 -u mangafire_cdp.py {cslug} --out {d}")
    tail = [l for l in o.strip().splitlines() if l.startswith("{")]
    try:
        r = json.loads(tail[-1]) if tail else {}
    except Exception:
        r = {}
    if rc != 0 or not r.get("ok"):
        log(f"    STOP: download gagal ch{ch}: {o[-300:]}")
        sys.exit(1)
    n_src = int(r.get("pages", 0))
    log(f"    download ok pages={n_src} files={r.get('files')} {r.get('mb')} MB")
    log(f"--- ch{ch} translate...")
    rc, o = run(f"cd {HOME} && python3 -u softkomik_ai_translate.py --dir {d} --slug \"{SLUG}\" --out {out} --translator deepseek --workers 4")
    summ = [l for l in o.splitlines() if l.startswith("selesai:")]
    log(f"    translate rc={rc} {summ[-1] if summ else o[-300:]}")
    if rc != 0 or not summ or "fail=0" not in summ[-1]:
        log(f"    STOP: translate gagal ch{ch}")
        sys.exit(1)
    rc, _ = run(f"cd {out} && zip -q -0 ../{cslug}_id_translated.cbz *_id.*")
    cbz = f"{HOME}/downloads/mangafire/{cslug}_id_translated.cbz"
    log(f"    cbz rc={rc} " + (f"{os.path.getsize(cbz)/1048576:.1f} MB" if os.path.exists(cbz) else "MISSING"))
    rc, o = run(f"cd {HOME} && python3 -u softkomik_upload_chapter.py --dir {out} --slug \"{SLUG}\" --title \"{TITLE}\" --chapter {ch}")
    m = re.search(r'"job_id": "([0-9a-f]+)"', o)
    if rc != 0 or not m:
        log(f"    STOP: upload gagal ch{ch}: {o[-400:]}")
        sys.exit(1)
    jid = m.group(1)
    st, err = poll_job(jid, ch)
    log(f"    upload job {jid} -> {st} {err[:120]}")
    if st != "completed":
        log(f"    STOP: job tidak completed di ch{ch}")
        sys.exit(1)
    total += n_src

try:
    d = json.loads(urllib.request.urlopen(urllib.request.Request(
        f"https://member.softkomik.co/api/member/my-komik/{SLUG}", headers=H), timeout=30).read())
    chs = d.get("chapters") or []
    nums = sorted(float(c["chapter"]) for c in chs if re.match(r"^[0-9.]+$", str(c.get("chapter", ""))))
    log(f"=== VERIFY chapters={len(chs)} latest={(d.get('data') or {}).get('latest_chapter')} nums={nums}")
    for c in chs:
        if float(c["chapter"]) >= 23:
            log(f"    ch{c.get('chapter')} id={c.get('_id')} files={len(c.get('imageSrc') or [])}")
except Exception as e:
    log(f"verify err {e}")
log(f"=== DONE total_pages_translated={total} ===")
