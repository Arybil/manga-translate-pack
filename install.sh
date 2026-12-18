#!/usr/bin/env bash
# Installer manga-translate-pack: skills -> $HERMES_HOME/skills, scripts -> ~, CLI `mt` -> ~/.local/bin
# Pakai: bash install.sh [--hermes-home ~/.hermes] [--bin-dir ~] [--cli-dir ~/.local/bin]
set -euo pipefail

HERMES_HOME="${HERMES_HOME:-$HOME/.hermes}"
BIN_DIR="$HOME"
CLI_DIR="$HOME/.local/bin"
while [ $# -gt 0 ]; do
  case "$1" in
    --hermes-home) HERMES_HOME="$2"; shift 2 ;;
    --bin-dir)     BIN_DIR="$2"; shift 2 ;;
    --cli-dir)     CLI_DIR="$2"; shift 2 ;;
    *) echo "arg tidak dikenal: $1"; exit 1 ;;
  esac
done

SRC="$(cd "$(dirname "$0")" && pwd)"
echo "== install dari $SRC"
echo "   skills  -> $HERMES_HOME/skills"
echo "   scripts -> $BIN_DIR"
echo "   cli     -> $CLI_DIR/mt"

mkdir -p "$HERMES_HOME/skills/media" "$HERMES_HOME/skills/web" "$CLI_DIR" "$BIN_DIR"
for d in media/manga-auto-translate media/comix-li-download media/nhentai-download web/softkomik-ai-translate; do
  rm -rf "$HERMES_HOME/skills/$d"
  cp -r "$SRC/skills/$d" "$HERMES_HOME/skills/$d"
done

cp "$SRC/scripts/"*.py "$BIN_DIR/"
chmod +x "$BIN_DIR"/manga_to_translate.py "$BIN_DIR"/softkomik_ai_translate.py \
         "$BIN_DIR"/softkomik_upload_chapter.py "$BIN_DIR"/softkomik_create_comic.py \
         "$BIN_DIR"/run_batch_chapters.py "$BIN_DIR"/comix_cdp.py \
         "$BIN_DIR"/nhentai_dl.py "$BIN_DIR"/nhentai_search.py \
         "$BIN_DIR"/dl_generic.py "$BIN_DIR"/pipeline_generic.py \
         "$BIN_DIR"/mangafire_cdp.py "$BIN_DIR"/pipeline_mangafire.py 2>/dev/null || true

install -m 755 "$SRC/bin/mt" "$CLI_DIR/mt"

if [ ! -f "$BIN_DIR/.softkomik.env" ]; then
  cp "$SRC/env.example" "$BIN_DIR/.softkomik.env"
  chmod 600 "$BIN_DIR/.softkomik.env"
  echo "   ! $BIN_DIR/.softkomik.env dibuat dari template — isi SOFTKOMIK_COOKIE dulu"
fi

python3 -c "import sys, py_compile; [py_compile.compile(p, doraise=True) for p in sys.argv[1:]]" \
  "$BIN_DIR"/manga_to_translate.py "$BIN_DIR"/softkomik_ai_translate.py \
  "$BIN_DIR"/softkomik_upload_chapter.py "$BIN_DIR"/softkomik_create_comic.py \
  "$BIN_DIR"/run_batch_chapters.py "$BIN_DIR"/comix_cdp.py \
  "$BIN_DIR"/nhentai_dl.py "$BIN_DIR"/nhentai_search.py \
  "$BIN_DIR"/dl_generic.py "$BIN_DIR"/pipeline_generic.py \
  "$BIN_DIR"/mangafire_cdp.py "$BIN_DIR"/pipeline_mangafire.py
echo "== syntax OK"

python3 - <<'PY'
for mod in ("requests", "websockets"):
    try:
        __import__(mod); print(f"== dependency '{mod}' OK")
    except ImportError:
        print(f"== PERINGATAN: '{mod}' belum ada -> pip install {mod}")
PY
echo "== selesai. Tes: mt status <slug>"
