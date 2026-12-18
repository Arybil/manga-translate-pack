#!/usr/bin/env python3
"""Generic pipeline: wait download -> translate -> cbz -> upload -> poll.

Usage: python3 pipeline_generic.py <pairs_file> <softkomik_slug> <title> <dl_log> <batch_log>
"""
import json, os, re, subprocess, sys, time, urllib.request

HOME = os.path.expanduser("~")
PAIRS_FILE, SLUG, TITLE, DL_LOG, LOG = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]
PAIRS = [l.split() for l in open(PAIRS_FILE) if l.strip()]

def envload():
    e = {}
    for l in open(f"{HOME}/.softkomik.env"):
        l = l.strip()
        if "=" in l and not l.startswith("#"):
            k, v = l.split("=", 1); e[k] = v.strip('"')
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

def _num(x):
    try:
        return float(str(x).strip())
    except Exception:
        return None

def chapter_exists(ch):
    # label Softkomik di-zero-pad ("005", "0010", "002.3") -> bandingkan sebagai angka
    try:
        d = json.loads(urllib.request.urlopen(urllib.request.Request(
            f"https://member.softkomik.co/api/member/my-komik/{SLUG}", headers=H), timeout=30).read())
        for c in (d.get("chapters") or []):
            if _num(c.get("chapter")) is not None and _num(c.get("chapter")) == _num(ch) and c.get("imageSrc"):
                return True
    except Exception as e:
        log(f"detail err {e}")
    return False

def poll_job(jid, ch, timeout=1800):
    # jobs list di-cap 20 item -> kalau job hilang dari list, cek chapter-nya dulu
    t0 = time.time()
    miss = 0
    while time.time() - t0 < timeout:
        try:
            d = json.loads(urllib.request.urlopen(urllib.request.Request(
                "https://member.softkomik.co/api/member/chapter-upload-jobs", headers=H), timeout=30).read())
            j = [x for x in (d.get("data") or []) if x.get("job_id") == jid]
            if j:
                miss = 0
                if j[0]["status"] in ("completed", "failed"):
                    return j[0]["status"], j[0].get("error_message") or ""
            else:
                miss += 1
                if chapter_exists(ch):
                    return "completed", "job gone from list; chapter verified"
                if miss >= 9:
                    return "gone", "job hilang dari list dan chapter belum ada"
        except Exception as e:
            log(f"poll err {e}")
        time.sleep(10)
    return "timeout", ""

def wait_downloaded(ch, timeout=5400):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            txt = open(DL_LOG).read()
        except FileNotFoundError:
            txt = ""
        if f"ch{ch} OK files=" in txt:
            return True
        if f"ch{ch} FAILED" in txt:
            return False
        time.sleep(5)
    return False

open(LOG, "w").close()
log(f"=== START pipeline ({len(PAIRS)} chapters) slug={SLUG} ===")
total = 0
for cid, ch in PAIRS:
    log(f"--- ch{ch} cid={cid}: wait download...")
    if not wait_downloaded(ch):
        log(f"STOP: download ch{ch} tidak siap"); sys.exit(1)
    d = f"{HOME}/downloads/comix/{cid}"
    out = d + "_id"
    n_src = len([x for x in os.listdir(d) if x.lower().endswith((".webp", ".jpg", ".png"))])
    log(f"--- ch{ch} pages={n_src} translate...")
    rc, o = run(f"cd {HOME} && python3 -u softkomik_ai_translate.py --dir {d} --slug \"{SLUG}\" --out {out} --translator deepseek --workers 4")
    summ = [l for l in o.splitlines() if l.startswith("selesai:")]
    log(f"    translate rc={rc} {summ[-1] if summ else o[-300:]}")
    if rc != 0 or not summ or "fail=0" not in summ[-1]:
        log(f"    STOP: translate gagal ch{ch}"); sys.exit(1)
    rc, _ = run(f"cd {out} && zip -q -0 ../{cid}_id_translated.cbz *_id.*")
    cbz = f"{HOME}/downloads/comix/{cid}_id_translated.cbz"
    log(f"    cbz rc={rc} {os.path.getsize(cbz)/1048576:.1f} MB" if os.path.exists(cbz) else f"    cbz MISSING rc={rc}")
    rc, o = run(f"cd {HOME} && python3 -u softkomik_upload_chapter.py --dir {out} --slug \"{SLUG}\" --title \"{TITLE}\" --chapter {ch}")
    m = re.search(r'"job_id": "([0-9a-f]+)"', o)
    if rc != 0 or not m:
        log(f"    STOP: upload gagal ch{ch}: {o[-400:]}"); sys.exit(1)
    jid = m.group(1)
    st, err = poll_job(jid, ch)
    log(f"    upload job {jid} -> {st} {err[:120]}")
    if st != "completed":
        log(f"    STOP: job tidak completed di ch{ch}"); sys.exit(1)
    total += n_src

try:
    d = json.loads(urllib.request.urlopen(urllib.request.Request(
        f"https://member.softkomik.co/api/member/my-komik/{SLUG}", headers=H), timeout=30).read())
    chs = d.get("chapters") or []
    nums = sorted(float(c["chapter"]) for c in chs if re.match(r'^[0-9.]+$', str(c.get("chapter", ""))))
    log(f"=== VERIFY chapters={len(chs)} latest={(d.get('data') or {}).get('latest_chapter')} nums={nums}")
    for c in chs:
        log(f"    ch{c.get('chapter')} id={c.get('_id')} files={len(c.get('imageSrc') or [])}")
except Exception as e:
    log(f"verify err {e}")
log(f"=== DONE total_pages_translated={total} ===")
