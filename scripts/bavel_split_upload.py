#!/usr/bin/env python3
"""Split hasil translate COMIC BAVEL (629 hal, 384 MB) jadi beberapa part <= ~85 MB
(Cloudflare 413 di add-chapter untuk zip 384 MB) lalu upload tiap part sbg chapter 1..N."""
import json, os, re, shutil, subprocess, sys, time, urllib.request

HOME = os.path.expanduser("~")
SLUG = "comic-bavel-2026-08-bahasa-indonesia"
TITLE = "COMIC BAVEL 2026-08"
SRC = f"{HOME}/downloads/nhentai/666487_COMIC_BAVEL_2026-08_id"
PARTS = f"{HOME}/downloads/nhentai/666487_parts"
LIMIT = 85 * 1024 * 1024
LOG = f"{HOME}/bavel_upload.log"

def env():
    e = {}
    for l in open(f"{HOME}/.softkomik.env"):
        l = l.strip()
        if "=" in l and not l.startswith("#"):
            k, v = l.split("=", 1); e[k] = v.strip('"')
    return e

CK = env()["SOFTKOMIK_COOKIE"]
H = {"Cookie": "tokkey=" + CK, "User-Agent": "Mozilla/5.0", "Accept": "application/json"}

def log(m):
    s = f"{time.strftime('%H:%M:%S')} {m}"
    print(s, flush=True)
    open(LOG, "a").write(s + "\n")

def api(path):
    return json.loads(urllib.request.urlopen(urllib.request.Request("https://member.softkomik.co" + path, headers=H), timeout=60).read())

def chapter_nums():
    d = api(f"/api/member/my-komik/{SLUG}")
    return {int(c["chapter"]) for c in (d.get("chapters") or []) if str(c.get("chapter", "")).isdigit()}

files = sorted(f for f in os.listdir(SRC) if "_id." in f)
parts, cur, tot = [], [], 0
for f in files:
    s = os.path.getsize(os.path.join(SRC, f))
    if cur and tot + s > LIMIT:
        parts.append(cur); cur, tot = [], 0
    cur.append(f); tot += s
if cur:
    parts.append(cur)
log(f"files={len(files)} -> {len(parts)} parts: {[len(p) for p in parts]}")

have = chapter_nums()
for i, part in enumerate(parts, 1):
    if i in have:
        log(f"ch{i} sudah ada — skip")
        continue
    pdir = os.path.join(PARTS, f"part{i}")
    os.makedirs(pdir, exist_ok=True)
    size = 0
    for f in part:
        dst = os.path.join(pdir, f)
        if not os.path.exists(dst):
            os.link(os.path.join(SRC, f), dst)
        size += os.path.getsize(os.path.join(SRC, f))
    log(f"--- part{i}: {len(part)} hal, {size/1048576:.1f} MB -> upload chapter {i}")
    p = subprocess.run([sys.executable, f"{HOME}/softkomik_upload_chapter.py", "--dir", pdir,
                        "--slug", SLUG, "--title", TITLE, "--chapter", str(i)],
                       capture_output=True, text=True)
    out = (p.stdout or "") + (p.stderr or "")
    m = re.search(r'"job_id": "([0-9a-f]+)"', out)
    log(f"    rc={p.returncode} job={m.group(1) if m else None} status_line={out.splitlines()[1][:120] if len(out.splitlines())>1 else out[:200]}")
    if not m:
        log("    STOP upload gagal")
        break
    jid = m.group(1)
    for _ in range(60):
        jobs = api("/api/member/chapter-upload-jobs").get("data") or []
        j = [x for x in jobs if x.get("job_id") == jid]
        if not j:
            break
        if j[0]["status"] in ("completed", "failed"):
            break
        time.sleep(10)
    st = None
    try:
        jobs = api("/api/member/chapter-upload-jobs").get("data") or []
        jj = [x for x in jobs if x.get("job_id") == jid]
        st = jj[0]["status"] if jj else "gone"
    except Exception:
        pass
    log(f"    job status: {st}")

d = api(f"/api/member/my-komik/{SLUG}")
chs = d.get("chapters") or []
log(f"=== VERIFY chapters={len(chs)} latest={(d.get('data') or {}).get('latest_chapter')}")
for c in sorted(chs, key=lambda x: str(x.get("chapter"))):
    log(f"    ch{c.get('chapter')} id={c.get('_id')} files={len(c.get('imageSrc') or [])}")
log("=== DONE")
