from __future__ import annotations

import argparse
import sys
from urllib.parse import urlparse
import webbrowser
import textwrap

from . import db as dbm
from .fetcher import fetch
from .parser import parse_feed
from .scheduler import run as schedule_run, run_once as schedule_run_once
from .opml import load_opml, dump_opml


def cmd_init(args):
    path = dbm.init_db(args.db)
    print(f"Initialized database at: {path}")


def ensure_db(args):
    if args.db:
        dbm.init_db(args.db)
    else:
        dbm.init_db(None)


def cmd_add(args):
    ensure_db(args)
    conn = dbm.get_connection(args.db)
    with dbm.tx(conn):
        feed_id = dbm.upsert_feed(conn, args.url, None, None)
    print(f"Added feed #{feed_id}: {args.url}")
    # Initial pull
    _pull_one(conn, feed_id, args.url, verbose=True)
    conn.close()


def _pull_one(conn, feed_id: int, url: str, verbose: bool = False):
    row = conn.execute("SELECT etag, last_modified FROM feeds WHERE id = ?", (feed_id,)).fetchone()
    etag = row["etag"] if row else None
    last_mod = row["last_modified"] if row else None
    try:
        code, headers, body = fetch(url, etag, last_mod)
    except Exception as e:
        print(f"Fetch failed: {e}")
        return
    if code == 304:
        if verbose:
            print(f"No updates for feed #{feed_id}")
        with dbm.tx(conn):
            dbm.record_feed_pulled(conn, feed_id)
        return
    base_url = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
    try:
        meta, items = parse_feed(body or b"", base_url)
    except Exception as e:
        print(f"Parse failed for {url}: {e}")
        return
    with dbm.tx(conn):
        # Update feed meta + headers
        dbm.upsert_feed(conn, url, meta.get("title"), meta.get("site_url"))
        dbm.update_feed_headers(conn, feed_id, headers.get("Etag"), headers.get("Last-Modified"))
        added = 0
        for it in items:
            if dbm.insert_article(conn, feed_id, it):
                added += 1
        dbm.record_feed_pulled(conn, feed_id)
    if verbose:
        print(f"Pulled {len(items)} items, added {added} new")


def cmd_pull(args):
    ensure_db(args)
    conn = dbm.get_connection(args.db)
    feeds = conn.execute("SELECT id, url FROM feeds ORDER BY id").fetchall()
    if not feeds:
        print("No feeds. Add one with: rss.py add <url>")
        return
    for f in feeds:
        print(f"Pulling feed #{f['id']} {f['url']} ...")
        _pull_one(conn, f["id"], f["url"], verbose=True)
    conn.close()


def cmd_feeds(args):
    ensure_db(args)
    conn = dbm.get_connection(args.db)
    rows = dbm.list_feeds(conn)
    for r in rows:
        title = r["title"] or "(no title)"
        print(f"#{r['id']:>3}  {title}  <{r['url']}>  every {r['fetch_interval_min']}m")
    conn.close()


def cmd_ls(args):
    ensure_db(args)
    conn = dbm.get_connection(args.db)
    rows = dbm.list_articles(
        conn,
        feed_id=args.feed,
        unread=True if args.unread else None,
        starred=True if args.starred else None,
        limit=args.limit,
    )
    for r in rows:
        flags = ("*" if r["is_starred"] else " ") + ("U" if not r["is_read"] else " ")
        date = (r["published_at"] or "").replace("T", " ")[:16]
        title = r["title"] or r["link"] or "(no title)"
        print(f"{flags} #{r['id']:>5} [{date}] {title}")
    conn.close()


def cmd_read(args):
    ensure_db(args)
    conn = dbm.get_connection(args.db)
    with dbm.tx(conn):
        updated = dbm.mark_article(conn, args.id, read=True)
    print(f"Marked read: {updated} article(s)")
    conn.close()


def cmd_interval(args):
    ensure_db(args)
    conn = dbm.get_connection(args.db)
    with dbm.tx(conn):
        n = dbm.set_interval(conn, args.id, args.minutes)
    print(f"Updated {n} feed(s)")
    conn.close()


def cmd_sync(args):
    if args.once:
        schedule_run_once(args.db, verbose=True)
    else:
        try:
            schedule_run(args.db, tick_seconds=args.tick, verbose=True)
        except KeyboardInterrupt:
            print("\nStopped.")


def cmd_opml_import(args):
    ensure_db(args)
    feeds = load_opml(args.path)
    conn = dbm.get_connection(args.db)
    added = 0
    with dbm.tx(conn):
        for url, title, site in feeds:
            dbm.upsert_feed(conn, url, title or None, site or None)
            added += 1
    print(f"Imported {added} feeds from OPML")
    conn.close()


def cmd_opml_export(args):
    ensure_db(args)
    conn = dbm.get_connection(args.db)
    rows = conn.execute("SELECT url, COALESCE(title, '') AS title FROM feeds ORDER BY id").fetchall()
    content = dump_opml([(r["url"], r["title"]) for r in rows], title=args.title)
    if args.path == "-":
        print(content)
    else:
        with open(args.path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"Exported {len(rows)} feeds to {args.path}")
    conn.close()


def cmd_star(args):
    ensure_db(args)
    conn = dbm.get_connection(args.db)
    with dbm.tx(conn):
        updated = dbm.mark_article(conn, args.id, starred=True)
    print(f"Starred: {updated} article(s)")
    conn.close()


def cmd_search(args):
    ensure_db(args)
    conn = dbm.get_connection(args.db)
    rows = dbm.search_articles(conn, args.query, limit=args.limit)
    for r in rows:
        flags = ("*" if r["is_starred"] else " ") + ("U" if not r["is_read"] else " ")
        date = (r["published_at"] or "").replace("T", " ")[:16]
        title = r["title"] or r["link"] or "(no title)"
        print(f"{flags} #{r['id']:>5} [{date}] {title}")
    conn.close()


def cmd_show(args):
    ensure_db(args)
    conn = dbm.get_connection(args.db)
    row = conn.execute(
        """
        SELECT id, title, link, author, summary, content, published_at, is_read, is_starred
          FROM articles WHERE id = ?
        """,
        (args.id,),
    ).fetchone()
    if not row:
        print(f"Article #{args.id} not found")
        conn.close()
        return
    title = row["title"] or "(no title)"
    print(f"#{row['id']}  {title}")
    if row["published_at"]:
        print(f"Date: {row['published_at'].replace('T',' ') }")
    if row["author"]:
        print(f"Author: {row['author']}")
    if row["link"]:
        print(f"Link: {row['link']}")
    body = row["content"] or row["summary"] or "(no content)"
    print("\n" + textwrap.fill(body, width=100))
    if args.read and not row["is_read"]:
        with dbm.tx(conn):
            dbm.mark_article(conn, row["id"], read=True)
        print("\nMarked as read.")
    if args.open and row["link"]:
        webbrowser.open(row["link"])
    conn.close()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="rss.py", description="Minimal RSS reader (CLI)")
    p.add_argument("--db", help="Path to sqlite database (default ./rss.db)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="Initialize database")
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("add", help="Add a feed and perform initial pull")
    s.add_argument("url")
    s.set_defaults(func=cmd_add)

    s = sub.add_parser("pull", help="Pull updates for all feeds")
    s.set_defaults(func=cmd_pull)

    s = sub.add_parser("feeds", help="List feeds")
    s.set_defaults(func=cmd_feeds)

    s = sub.add_parser("ls", help="List articles")
    s.add_argument("--feed", type=int, help="Filter by feed id")
    s.add_argument("--unread", action="store_true", help="Only unread")
    s.add_argument("--starred", action="store_true", help="Only starred")
    s.add_argument("--limit", type=int, default=50)
    s.set_defaults(func=cmd_ls)

    s = sub.add_parser("read", help="Mark an article as read")
    s.add_argument("id", type=int)
    s.set_defaults(func=cmd_read)

    s = sub.add_parser("star", help="Star an article")
    s.add_argument("id", type=int)
    s.set_defaults(func=cmd_star)

    s = sub.add_parser("search", help="Search articles")
    s.add_argument("query")
    s.add_argument("--limit", type=int, default=50)
    s.set_defaults(func=cmd_search)

    s = sub.add_parser("show", help="Show article details and content")
    s.add_argument("id", type=int)
    s.add_argument("--open", action="store_true", help="Open link in browser")
    s.add_argument("--read", action="store_true", help="Mark as read after showing")
    s.set_defaults(func=cmd_show)

    s = sub.add_parser("interval", help="Set fetch interval (minutes) for a feed")
    s.add_argument("id", type=int)
    s.add_argument("minutes", type=int)
    s.set_defaults(func=cmd_interval)

    s = sub.add_parser("sync", help="Run scheduler loop (or once)")
    s.add_argument("--once", action="store_true", help="Run due pulls once and exit")
    s.add_argument("--tick", type=int, default=60, help="Scheduler tick seconds")
    s.set_defaults(func=cmd_sync)

    s = sub.add_parser("opml-import", help="Import subscriptions from OPML file")
    s.add_argument("path", help="Path to OPML file")
    s.set_defaults(func=cmd_opml_import)

    s = sub.add_parser("opml-export", help="Export subscriptions to OPML file or '-' for stdout")
    s.add_argument("path")
    s.add_argument("--title", default="RSS Subscriptions")
    s.set_defaults(func=cmd_opml_export)

    return p


def main(argv=None):
    argv = argv or sys.argv[1:]
    parser = build_parser()
    args = parser.parse_args(argv)
    args.func(args)
