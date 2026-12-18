#!/usr/bin/env python3
"""Generic comix.li downloader.

Usage: python3 dl_generic.py <pairs_file> <comix_title_slug> <log_file>
pairs_file lines: "<cid> <chapter>"
"""
import json, os, subprocess, sys, time

HOME = os.path.expanduser("~")
PAIRS_FILE, SLUG, LOG = sys.argv[1], sys.argv[2], sys.argv[3]
PAIRS = [l.split() for l in open(PAIRS_FILE) if l.strip()]

def log(m):
    line = f"{time.strftime('%H:%M:%S')} {m}"
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")

open(LOG, "w").close()
for cid, ch in PAIRS:
    out = os.path.join(HOME, "downloads/comix", cid)
    url = f"https://comix.li/title/{SLUG}/{cid}-chapter-{ch}"
    ok = False
    for attempt in (1, 2, 3):
        log(f"ch{ch} cid={cid} attempt={attempt} start")
        try:
            p = subprocess.run(
                ["python3", os.path.join(HOME, "comix_cdp.py"), url, "--out", out],
                capture_output=True, text=True, timeout=1800)
            rc = p.returncode
            tail = (p.stdout or "").strip().splitlines()[-1:] or ["<no stdout>"]
        except subprocess.TimeoutExpired:
            rc, tail = -9, ["<timeout>"]
        log(f"ch{ch} rc={rc} {tail[-1][:300]}")
        if rc == 0:
            try:
                r = json.loads(tail[-1])
                nfiles = len(os.listdir(out)) if os.path.isdir(out) else 0
                if r.get("segments", 0) > 0 and nfiles > 0 and nfiles >= r.get("segments", 0):
                    ok = True
                    break
            except Exception as e:
                log(f"ch{ch} parse err {e}")
        if os.path.isdir(out):
            subprocess.run(["rm", "-rf", out])
        time.sleep(5)
    if not ok:
        log(f"ch{ch} FAILED — stop")
        sys.exit(1)
    log(f"ch{ch} OK files={len(os.listdir(out))}")
log("ALL DOWNLOADS DONE")
