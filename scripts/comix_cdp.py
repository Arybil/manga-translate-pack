#!/usr/bin/env python3
"""Standalone comix.li chapter downloader via Chrome DevTools Protocol (CDP).

Kenapa browser: gambar di `https://pq<N>.<random>.site/hi/<token>` kena Cloudflare dari curl
(403), sedangkan dari page context lolos (200).

Butuh satu browser dengan remote debugging terbuka. Contoh: Steel Browser di
`http://127.0.0.1:9222` (default). Pakai:

    python3 comix_cdp.py "https://comix.li/title/<slug>/<cid>-chapter-<n>" --out downloads/comix/<cid>

Hasil: `<out>/001.webp, 002.webp, ...` (ext ikut content-type).

Dependency: `websockets>=12` (stdlib lainnya). Install: pip install websockets
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

EXT = {"image/webp": ".webp", "image/jpeg": ".jpg", "image/png": ".png", "image/avif": ".avif"}

_HARVEST_JS = """(() => JSON.stringify([...document.querySelectorAll('.rpage-page')].map(d=>{
  const i=d.querySelector('img'); return {p:d.dataset.page, src: i? (i.getAttribute('src')||i.currentSrc):null};})))()"""

_FETCH_JS = """(async () => {
  const items = __ITEMS__;
  const out = [];
  for (const it of items) {
    try {
      const r = await fetch(it.src);
      if (!r.ok) { out.push({p: it.p, err: 'HTTP ' + r.status}); continue; }
      const ct = r.headers.get('content-type') || 'image/webp';
      const buf = await r.arrayBuffer();
      const bytes = new Uint8Array(buf);
      let bin = '';
      const CH = 0x8000;
      for (let i = 0; i < bytes.length; i += CH) {
        bin += String.fromCharCode.apply(null, bytes.subarray(i, i + CH));
      }
      out.push({p: it.p, ct: ct, n: bytes.length, b64: btoa(bin)});
    } catch (e) { out.push({p: it.p, err: String(e).slice(0, 200)}); }
  }
  return JSON.stringify(out);
})()"""


def parse_cid(url: str) -> str:
    m = re.search(r"/(\d+)-chapter-\d+", url)
    if not m:
        sys.exit(f"tidak bisa baca chapter id dari URL: {url}")
    return m.group(1)


class CDPTab:
    """Satu tab Chrome baru lewat CDP websocket."""

    def __init__(self, cdp_url: str = "http://127.0.0.1:9222", url: str = "about:blank"):
        try:
            from websockets.sync.client import connect
        except ImportError:
            sys.exit("butuh paket 'websockets': pip install websockets")
        self.cdp_url = cdp_url.rstrip("/")
        req = urllib.request.Request(f"{self.cdp_url}/json/new?{url}", method="PUT")
        with urllib.request.urlopen(req, timeout=20) as r:
            self.info = json.loads(r.read())
        self.ws = connect(self.info["webSocketDebuggerUrl"], max_size=None, open_timeout=30)
        self._id = 0

    def send(self, method: str, **params):
        self._id += 1
        mid = self._id
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"CDP {method}: {msg['error']}")
                return msg.get("result", {})

    def goto(self, url: str, wait: float = 2.0):
        self.send("Page.enable")
        self.send("Page.navigate", url=url)
        time.sleep(wait)

    def js(self, expr: str, await_promise: bool = True, timeout: float = 180.0):
        r = self.send("Runtime.evaluate", expression=expr, returnByValue=True,
                      awaitPromise=await_promise, timeout=timeout * 1000)
        if "exceptionDetails" in r:
            raise RuntimeError("JS error: " + json.dumps(r["exceptionDetails"])[:300])
        return r.get("result", {}).get("value")

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass
        try:
            urllib.request.urlopen(f"{self.cdp_url}/json/close/{self.info['id']}", timeout=10).read()
        except Exception:
            pass


def _segments(tab: CDPTab) -> int:
    try:
        return int(tab.js("document.querySelectorAll('.rpage-progress__seg').length") or 0)
    except Exception:
        return 0


def _wait_for_segments(tab: CDPTab, url: str, total_wait: float = 45.0) -> int:
    """Tunggu reader selesai render (segments > 0). Retry navigate sekali kalau kosong."""
    t0 = time.time()
    while time.time() - t0 < total_wait:
        n = _segments(tab)
        if n:
            return n
        time.sleep(2)
    tab.goto(url)
    t0 = time.time()
    while time.time() - t0 < total_wait:
        n = _segments(tab)
        if n:
            return n
        time.sleep(2)
    return 0


def _click(tab: CDPTab, idx: int):
    tab.js(f"(() => {{ const s=document.querySelectorAll('.rpage-progress__seg')[{idx}]; "
           f"if(s) s.click(); return 1; }})()")


def _harvest(tab: CDPTab):
    return json.loads(tab.js(_HARVEST_JS))


def _job(op: urllib.request.OpenerDirector, method: str, url: str, headers=None, data=None, timeout=60):
    req = urllib.request.Request(url, headers=headers or {}, method=method, data=data)
    with op.open(req, timeout=timeout) as r:
        return r.status, r.read().decode("utf-8", "replace")


def download_chapter(url: str, outdir: str, cdp_url: str = "http://127.0.0.1:9222",
                     click_delay: float = 1.05, batch: int = 8, wait: float = 45.0) -> dict:
    cid = parse_cid(url)
    tab = CDPTab(cdp_url, url="about:blank")
    try:
        tab.goto(url)
        n = _wait_for_segments(tab, url, wait)
        title = tab.js("document.title")
        if not n:
            return {"ok": False, "msg": "segments=0 setelah 2x load", "title": title, "cid": cid}

        for i in range(n):
            _click(tab, i)
            time.sleep(click_delay)
        time.sleep(2)
        srcs = _harvest(tab)

        # halaman yang belum punya src: klik segmennya lagi
        for _ in range(2):
            missing = [s for s in srcs if not s.get("src")]
            if not missing:
                break
            for s in missing:
                try:
                    _click(tab, int(s["p"]) - 1)
                except Exception:
                    pass
                time.sleep(click_delay)
            time.sleep(2)
            srcs = _harvest(tab)

        missing = [s["p"] for s in srcs if not s.get("src")]
        os.makedirs(outdir, exist_ok=True)
        done, failed = [], []

        def fetch_write(chunk):
            payload = json.dumps([{"p": s["p"], "src": s["src"]} for s in chunk])
            try:
                res = json.loads(tab.js(_FETCH_JS.replace("__ITEMS__", payload)))
            except Exception as ex:
                res = [{"p": s["p"], "err": "exc: " + str(ex)[:120]} for s in chunk]
            for it in res:
                if it.get("b64"):
                    ext = EXT.get((it.get("ct") or "").split(";")[0].strip(), ".webp")
                    fn = os.path.join(outdir, f"{int(it['p']):03d}{ext}")
                    with open(fn, "wb") as f:
                        f.write(base64.b64decode(it["b64"]))
                    done.append(it["p"])
                else:
                    failed.append(it)

        for start in range(0, len(srcs), batch):
            chunk = [s for s in srcs[start:start + batch] if s.get("src")]
            if chunk:
                fetch_write(chunk)
                print(f"  batch {start + len(chunk)}/{len(srcs)} ok={len(done)} fail={len(failed)}", flush=True)

        if failed:
            retry = []
            for f_ in failed:
                s = next((x for x in srcs if x["p"] == f_["p"] and x.get("src")), None)
                if s:
                    retry.append(s)
            failed = []
            for start in range(0, len(retry), 3):
                fetch_write(retry[start:start + 3])

        files = sorted(os.listdir(outdir))
        total = sum(os.path.getsize(os.path.join(outdir, x)) for x in files)
        return {"ok": not failed and not missing, "cid": cid, "title": title, "segments": n,
                "files": len(files), "mb": round(total / 1048576, 1),
                "missing_src": missing, "failed_fetch": failed}
    finally:
        tab.close()


def main() -> None:
    ap = argparse.ArgumentParser(description="Download chapter comix.li via CDP")
    ap.add_argument("url", help="https://comix.li/title/<slug>/<cid>-chapter-<n>")
    ap.add_argument("--out", default="", help="folder output (default: ~/downloads/comix/<cid>)")
    ap.add_argument("--cdp", default=os.environ.get("CDP_URL", "http://127.0.0.1:9222"))
    ap.add_argument("--wait", type=float, default=45.0, help="detik tunggu reader render")
    args = ap.parse_args()
    cid = parse_cid(args.url)
    out = os.path.expanduser(args.out or f"~/downloads/comix/{cid}")
    r = download_chapter(args.url, out, cdp_url=args.cdp, wait=args.wait)
    print(json.dumps(r, ensure_ascii=False))
    sys.exit(0 if r.get("ok") else 1)


if __name__ == "__main__":
    main()
