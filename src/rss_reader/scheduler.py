from __future__ import annotations

import time
from .db import get_connection, due_feeds, utcnow_str
from .fetcher import fetch
from .parser import parse_feed
from urllib.parse import urlparse


def run(db_path: str | None = None, tick_seconds: int = 60, verbose: bool = True):
    conn = get_connection(db_path)
    try:
        while True:
            now = utcnow_str()
            feeds = due_feeds(conn, now)
            if verbose:
                print(f"[sync] {now} due: {len(feeds)}")
            for f in feeds:
                _pull_one(conn, f["id"], f["url"], verbose=verbose)
            time.sleep(tick_seconds)
    finally:
        conn.close()


def run_once(db_path: str | None = None, verbose: bool = True):
    conn = get_connection(db_path)
    try:
        now = utcnow_str()
        feeds = due_feeds(conn, now)
        if verbose:
            print(f"[sync-once] {now} due: {len(feeds)}")
        for f in feeds:
            _pull_one(conn, f["id"], f["url"], verbose=verbose)
    finally:
        conn.close()


def _pull_one(conn, feed_id: int, url: str, verbose: bool = False):
    row = conn.execute("SELECT etag, last_modified FROM feeds WHERE id = ?", (feed_id,)).fetchone()
    etag = row["etag"] if row else None
    last_mod = row["last_modified"] if row else None
    try:
        code, headers, body = fetch(url, etag, last_mod)
        # mark pulled regardless of 200/304 for interval pacing
        from .db import record_feed_pulled, upsert_feed, update_feed_headers

        base_url = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
        if code != 304 and body:
            meta, items = parse_feed(body, base_url)
            with conn:
                upsert_feed(conn, url, meta.get("title"), meta.get("site_url"))
                update_feed_headers(conn, feed_id, headers.get("Etag"), headers.get("Last-Modified"))
                added = 0
                from .db import insert_article

                for it in items:
                    if insert_article(conn, feed_id, it):
                        added += 1
                record_feed_pulled(conn, feed_id)
            if verbose:
                print(f"[pull] feed #{feed_id} {url} -> {len(items)} items, +{added}")
        else:
            with conn:
                from .db import record_feed_pulled

                record_feed_pulled(conn, feed_id)
            if verbose:
                print(f"[pull] feed #{feed_id} {url} -> 304 not modified")
    except Exception as e:
        if verbose:
            print(f"[pull] feed #{feed_id} error: {e}")

