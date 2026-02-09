from __future__ import annotations

import hashlib
import html
import re
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Tuple, Dict, Any, List
from urllib.parse import urljoin
import xml.etree.ElementTree as ET


def _text(el):
    if el is None:
        return None
    return (el.text or "").strip() or None


def _clean_html(s: str | None) -> str | None:
    return html.unescape(s) if s else None


def _parse_date(s: str | None) -> str | None:
    if not s:
        return None
    # Try RFC822/1123 first
    try:
        dt = parsedate_to_datetime(s)
        if dt.tzinfo:
            dt = dt.astimezone(tz=None).replace(tzinfo=None)
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception:
        pass
    # Try ISO8601 variants
    for fmt in (
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
    ):
        try:
            dt = datetime.strptime(s[:19], fmt)
            return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            continue
    return None


def _hash_content(*parts: str | None) -> str:
    m = hashlib.sha256()
    for p in parts:
        if p:
            m.update(p.encode("utf-8", errors="ignore"))
            m.update(b"\x00")
    return m.hexdigest()


def parse_feed(xml_bytes: bytes, base_url: str) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Parse RSS 2.0 or Atom feed into feed meta and items.

    Returns: (feed_meta, items)
    feed_meta: {title, site_url}
    items: list of {guid, title, link, author, summary, content, published_at, hash}
    """
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as e:
        raise ValueError(f"Invalid XML: {e}")

    tag = root.tag.lower()
    if tag.endswith("rss") or tag.endswith("rdf") or root.find("channel") is not None:
        return _parse_rss(root, base_url)
    # Atom (default namespace)
    return _parse_atom(root, base_url)


def _parse_rss(root: ET.Element, base_url: str):
    channel = root.find("channel") if root.find("channel") is not None else root
    title = _text(channel.find("title"))
    link = _text(channel.find("link"))
    site_url = link if link else base_url

    items: list[dict] = []
    for item in channel.findall("item"):
        guid = _text(item.find("guid")) or _text(item.find("link"))
        title_i = _text(item.find("title"))
        link_i = _text(item.find("link"))
        desc = _text(item.find("description"))
        content_el = item.find("{http://purl.org/rss/1.0/modules/content/}encoded")
        content = _text(content_el)
        author = _text(item.find("author"))
        pub = _parse_date(_text(item.find("pubDate")))
        if link_i:
            link_i = urljoin(base_url, link_i)
        if not content:
            content = desc
        item_hash = _hash_content(guid, link_i, title_i, content or desc)
        items.append(
            {
                "guid": guid,
                "title": _clean_html(title_i),
                "link": link_i,
                "author": author,
                "summary": _clean_html(desc),
                "content": _clean_html(content),
                "published_at": pub,
                "hash": item_hash,
            }
        )
    return {"title": title, "site_url": site_url}, items


def _parse_atom(root: ET.Element, base_url: str):
    ns = {
        "a": "http://www.w3.org/2005/Atom",
    }
    title = _text(root.find("a:title", ns))
    link_alt = None
    for lk in root.findall("a:link", ns):
        rel = lk.attrib.get("rel", "alternate")
        if rel == "alternate":
            link_alt = lk.attrib.get("href")
            break
    site_url = urljoin(base_url, link_alt) if link_alt else base_url

    items: list[dict] = []
    for entry in root.findall("a:entry", ns):
        guid = _text(entry.find("a:id", ns))
        title_i = _text(entry.find("a:title", ns))
        # prefer alternate link
        link_i = None
        for lk in entry.findall("a:link", ns):
            rel = lk.attrib.get("rel", "alternate")
            if rel == "alternate":
                link_i = lk.attrib.get("href")
                break
        link_i = urljoin(base_url, link_i) if link_i else None
        author_el = entry.find("a:author/a:name", ns)
        author = _text(author_el)
        summary = _text(entry.find("a:summary", ns))
        content_el = entry.find("a:content", ns)
        content = _text(content_el)
        published = _parse_date(_text(entry.find("a:published", ns)) or _text(entry.find("a:updated", ns)))

        if not content:
            content = summary
        item_hash = _hash_content(guid, link_i, title_i, content or summary)

        items.append(
            {
                "guid": guid or link_i or title_i,
                "title": _clean_html(title_i),
                "link": link_i,
                "author": author,
                "summary": _clean_html(summary),
                "content": _clean_html(content),
                "published_at": published,
                "hash": item_hash,
            }
        )
    return {"title": title, "site_url": site_url}, items

