#!/usr/bin/env python3
"""Search nhentai galleries using the public API v2."""

import argparse
import json
import sys
import urllib.parse
import urllib.request

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Safari/537.36"
)
API = "https://nhentai.net/api/v2/search"


def fetch(query: str, page: int) -> dict:
    url = f"{API}?{urllib.parse.urlencode({'query': query, 'page': page})}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": UA, "Referer": "https://nhentai.net/"},
    )
    with urllib.request.urlopen(req, timeout=45) as response:
        return json.loads(response.read().decode())


def main() -> None:
    parser = argparse.ArgumentParser(description="Search nhentai gallery IDs")
    parser.add_argument("query", nargs="+", help="search query")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args()

    if args.limit < 1:
        parser.error("--limit must be at least 1")
    if args.page < 1:
        parser.error("--page must be at least 1")

    try:
        data = fetch(" ".join(args.query), args.page)
    except Exception as exc:
        sys.exit(f"search failed: {exc}")

    results = (data.get("result") or [])[: args.limit]
    if args.json:
        print(json.dumps(results, ensure_ascii=False))
        return

    if not results:
        print("no results")
        return

    for item in results:
        gallery_id = item.get("id")
        title = (
            item.get("english_title")
            or item.get("pretty")
            or item.get("title")
            or ""
        )
        pages = item.get("num_pages", "?")
        print(f"{gallery_id}\t{pages} pages\t{title}")


if __name__ == "__main__":
    main()
