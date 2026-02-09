from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime


DEFAULT_DB_PATH = os.environ.get("RSS_DB", os.path.join(os.getcwd(), "rss.db"))


def utcnow_str() -> str:
    return datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    path = db_path or DEFAULT_DB_PATH
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def tx(conn: sqlite3.Connection):
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def init_db(db_path: str | None = None) -> str:
    conn = get_connection(db_path)
    with tx(conn) as c:
        # feeds table
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS feeds (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT UNIQUE NOT NULL,
                title TEXT,
                site_url TEXT,
                etag TEXT,
                last_modified TEXT,
                fetch_interval_min INTEGER DEFAULT 15,
                last_pulled_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )

        # articles table
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS articles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                feed_id INTEGER NOT NULL,
                guid TEXT,
                title TEXT,
                link TEXT,
                author TEXT,
                summary TEXT,
                content TEXT,
                published_at TEXT,
                fetched_at TEXT NOT NULL,
                hash TEXT,
                is_read INTEGER DEFAULT 0,
                is_starred INTEGER DEFAULT 0,
                FOREIGN KEY(feed_id) REFERENCES feeds(id),
                UNIQUE(feed_id, guid)
            );
            """
        )

        c.execute("CREATE INDEX IF NOT EXISTS idx_articles_link ON articles(link);")
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_articles_flags ON articles(is_read, is_starred);"
        )

    # Ensure evolving columns exist for older dbs
    ensure_schema(conn)
    conn.close()
    return db_path or DEFAULT_DB_PATH


def ensure_schema(conn: sqlite3.Connection) -> None:
    # Add last_pulled_at if missing
    cols = {r[1] for r in conn.execute("PRAGMA table_info(feeds)")}
    if "last_pulled_at" not in cols:
        conn.execute("ALTER TABLE feeds ADD COLUMN last_pulled_at TEXT")
    # Indices that may be added over time
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_feeds_lastpull ON feeds(last_pulled_at)"
    )


def upsert_feed(conn: sqlite3.Connection, url: str, title: str | None, site_url: str | None,
                etag: str | None = None, last_modified: str | None = None,
                fetch_interval_min: int | None = None) -> int:
    now = utcnow_str()
    # Try insert
    try:
        cur = conn.execute(
            """
            INSERT INTO feeds(url, title, site_url, etag, last_modified, fetch_interval_min, created_at, updated_at)
            VALUES(?,?,?,?,?,?,?,?)
            """,
            (url, title, site_url, etag, last_modified, fetch_interval_min or 15, now, now),
        )
        return cur.lastrowid
    except sqlite3.IntegrityError:
        # Update
        conn.execute(
            """
            UPDATE feeds
               SET title = COALESCE(?, title),
                   site_url = COALESCE(?, site_url),
                   etag = COALESCE(?, etag),
                   last_modified = COALESCE(?, last_modified),
                   fetch_interval_min = COALESCE(?, fetch_interval_min),
                   updated_at = ?
             WHERE url = ?
            """,
            (title, site_url, etag, last_modified, fetch_interval_min, now, url),
        )
        row = conn.execute("SELECT id FROM feeds WHERE url = ?", (url,)).fetchone()
        return int(row["id"]) if row else -1


def update_feed_headers(conn: sqlite3.Connection, feed_id: int, etag: str | None, last_modified: str | None):
    conn.execute(
        "UPDATE feeds SET etag = ?, last_modified = ?, updated_at = ? WHERE id = ?",
        (etag, last_modified, utcnow_str(), feed_id),
    )


def record_feed_pulled(conn: sqlite3.Connection, feed_id: int):
    conn.execute(
        "UPDATE feeds SET last_pulled_at = ?, updated_at = ? WHERE id = ?",
        (utcnow_str(), utcnow_str(), feed_id),
    )


def insert_article(conn: sqlite3.Connection, feed_id: int, item: dict) -> bool:
    try:
        conn.execute(
            """
            INSERT OR IGNORE INTO articles(
                feed_id, guid, title, link, author, summary, content,
                published_at, fetched_at, hash, is_read, is_starred
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                feed_id,
                item.get("guid"),
                item.get("title"),
                item.get("link"),
                item.get("author"),
                item.get("summary"),
                item.get("content"),
                item.get("published_at"),
                utcnow_str(),
                item.get("hash"),
                0,
                0,
            ),
        )
        return True
    except sqlite3.IntegrityError:
        return False


def mark_article(conn: sqlite3.Connection, article_id: int, read: bool | None = None, starred: bool | None = None) -> int:
    sets = []
    params: list[object] = []
    if read is not None:
        sets.append("is_read = ?")
        params.append(1 if read else 0)
    if starred is not None:
        sets.append("is_starred = ?")
        params.append(1 if starred else 0)
    if not sets:
        return 0
    params.extend([article_id])
    sql = f"UPDATE articles SET {', '.join(sets)} WHERE id = ?"
    cur = conn.execute(sql, params)
    return cur.rowcount


def list_feeds(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT id, url, COALESCE(title, '') AS title, site_url, fetch_interval_min, updated_at FROM feeds ORDER BY id"
    ).fetchall()


def list_articles(
    conn: sqlite3.Connection,
    feed_id: int | None = None,
    unread: bool | None = None,
    starred: bool | None = None,
    limit: int = 50,
    offset: int = 0,
):
    clauses = []
    params: list[object] = []
    if feed_id is not None:
        clauses.append("feed_id = ?")
        params.append(feed_id)
    if unread is True:
        clauses.append("is_read = 0")
    if starred is True:
        clauses.append("is_starred = 1")
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = (
        "SELECT id, feed_id, title, link, published_at, is_read, is_starred "
        f"FROM articles {where} ORDER BY COALESCE(published_at, fetched_at) DESC LIMIT ? OFFSET ?"
    )
    params.extend([limit, offset])
    return conn.execute(sql, params).fetchall()


def search_articles(conn: sqlite3.Connection, query: str, limit: int = 50):
    like = f"%{query}%"
    return conn.execute(
        """
        SELECT id, feed_id, title, link, published_at, is_read, is_starred
          FROM articles
         WHERE title LIKE ? OR summary LIKE ? OR content LIKE ?
         ORDER BY COALESCE(published_at, fetched_at) DESC
         LIMIT ?
        """,
        (like, like, like, limit),
    ).fetchall()


def set_interval(conn: sqlite3.Connection, feed_id: int, minutes: int) -> int:
    cur = conn.execute(
        "UPDATE feeds SET fetch_interval_min = ?, updated_at = ? WHERE id = ?",
        (minutes, utcnow_str(), feed_id),
    )
    return cur.rowcount


def due_feeds(conn: sqlite3.Connection, now_iso: str) -> list[sqlite3.Row]:
    # Simple due logic in SQL using string compare; fallback to Python check
    # We compute due if last_pulled_at is NULL or older than interval minutes.
    rows = conn.execute(
        "SELECT id, url, fetch_interval_min, last_pulled_at FROM feeds ORDER BY id"
    ).fetchall()
    from datetime import datetime, timedelta

    def parse(dt: str | None):
        if not dt:
            return None
        try:
            return datetime.strptime(dt, "%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            return None

    now = datetime.strptime(now_iso, "%Y-%m-%dT%H:%M:%SZ")
    due = []
    for r in rows:
        lp = parse(r["last_pulled_at"]) if "last_pulled_at" in r.keys() else None
        interval = int(r["fetch_interval_min"] or 15)
        if lp is None or lp + timedelta(minutes=interval) <= now:
            due.append(r)
    return due
