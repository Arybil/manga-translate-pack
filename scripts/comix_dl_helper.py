"""Helper download chapter comix.li via browser page context.

Dipakai dari browser_exec:
    import sys; sys.path.insert(0, "/home/administrator/.hermes/cache/scratch")
    import comix_dl_helper as C
    C.download_chapter(url=..., cid="5759819", outdir="/home/administrator/downloads/comix/5759819",
                       scratch_json="/home/administrator/.hermes/cache/scratch/comix_5759819_urls.json",
                       goto_url=goto_url, js=js, wait_for_load=wait_for_load,
                       ensure_real_tab=ensure_real_tab)

Resep dari skill comix-li-download: klik .rpage-progress__seg 1x per halaman (lazy load),
harvest src .rpage-page img, fetch per batch 8 di page context -> base64 -> tulis file.
"""
import base64
import json
import os
import time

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


def _click_seg(js, idx):
    js(f"(() => {{ const s=document.querySelectorAll('.rpage-progress__seg')[{idx}]; if(s) s.click(); return 1; }})()")


def download_chapter(url, cid, outdir, scratch_json, goto_url, js, wait_for_load, ensure_real_tab=None,
                     click_delay=1.05, batch=8):
    if ensure_real_tab:
        try:
            ensure_real_tab()
        except Exception:
            pass
    goto_url(url)
    wait_for_load()
    time.sleep(14)
    n = int(js("document.querySelectorAll('.rpage-progress__seg').length"))
    title = js("document.title")
    if not n:
        goto_url(url)
        wait_for_load()
        time.sleep(16)
        n = int(js("document.querySelectorAll('.rpage-progress__seg').length"))
    if not n:
        return {"ok": False, "msg": "segments=0 setelah 2x load", "title": title}

    for i in range(n):
        _click_seg(js, i)
        time.sleep(click_delay)
    time.sleep(2)
    srcs = json.loads(js(_HARVEST_JS))

    # retry halaman yang belum punya src: klik segmennya lagi
    for _ in range(2):
        missing = [s for s in srcs if not s.get("src")]
        if not missing:
            break
        for s in missing:
            try:
                _click_seg(js, int(s["p"]) - 1)
            except Exception:
                pass
            time.sleep(click_delay)
        time.sleep(2)
        srcs = json.loads(js(_HARVEST_JS))

    missing = [s["p"] for s in srcs if not s.get("src")]
    with open(scratch_json, "w") as f:
        json.dump(srcs, f)

    os.makedirs(outdir, exist_ok=True)
    done, failed = [], []
    for start in range(0, len(srcs), batch):
        chunk = [s for s in srcs[start:start + batch] if s.get("src")]
        if not chunk:
            continue
        payload = json.dumps([{"p": s["p"], "src": s["src"]} for s in chunk])
        try:
            res = json.loads(js(_FETCH_JS.replace("__ITEMS__", payload)))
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
                failed.append({"p": it["p"], "err": it.get("err")})

    # retry gagal dengan batch kecil
    if failed:
        retry = []
        for f_ in failed:
            s = next((x for x in srcs if x["p"] == f_["p"] and x.get("src")), None)
            if s:
                retry.append(s)
        failed = []
        for start in range(0, len(retry), 3):
            chunk = retry[start:start + 3]
            payload = json.dumps([{"p": s["p"], "src": s["src"]} for s in chunk])
            try:
                res = json.loads(js(_FETCH_JS.replace("__ITEMS__", payload)))
            except Exception as ex:
                res = [{"p": s["p"], "err": "exc2: " + str(ex)[:120]} for s in chunk]
            for it in res:
                if it.get("b64"):
                    ext = EXT.get((it.get("ct") or "").split(";")[0].strip(), ".webp")
                    fn = os.path.join(outdir, f"{int(it['p']):03d}{ext}")
                    with open(fn, "wb") as f:
                        f.write(base64.b64decode(it["b64"]))
                    done.append(it["p"])
                else:
                    failed.append({"p": it["p"], "err": it.get("err")})

    files = sorted(os.listdir(outdir))
    total = sum(os.path.getsize(os.path.join(outdir, x)) for x in files)
    return {"ok": not failed and not missing, "title": title, "segments": n,
            "files": len(files), "mb": round(total / 1048576, 1),
            "missing_src": missing, "failed_fetch": failed}
