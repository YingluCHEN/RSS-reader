from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import List, Tuple


def _collect_outlines(el: ET.Element, feeds: List[Tuple[str, str]]):
    for child in el.findall("outline"):
        xml_url = child.attrib.get("xmlUrl")
        html_url = child.attrib.get("htmlUrl")
        title = child.attrib.get("text") or child.attrib.get("title")
        if xml_url:
            feeds.append((xml_url, title or "", html_url or ""))
        # nested groups
        _collect_outlines(child, feeds)


def load_opml(path: str) -> List[tuple[str, str, str]]:
    tree = ET.parse(path)
    root = tree.getroot()
    body = root.find("body")
    feeds: List[tuple[str, str, str]] = []
    if body is not None:
        _collect_outlines(body, feeds)
    return feeds


def dump_opml(feeds: List[tuple[str, str]], title: str = "RSS Subscriptions") -> str:
    # feeds: list of (xmlUrl, title)
    root = ET.Element("opml", version="2.0")
    head = ET.SubElement(root, "head")
    t = ET.SubElement(head, "title")
    t.text = title
    body = ET.SubElement(root, "body")
    for url, name in feeds:
        ET.SubElement(
            body,
            "outline",
            text=name or url,
            title=name or url,
            type="rss",
            xmlUrl=url,
        )
    return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")


def loads_opml(data: bytes) -> List[tuple[str, str, str]]:
    root = ET.fromstring(data)
    body = root.find("body")
    feeds: List[tuple[str, str, str]] = []
    if body is not None:
        _collect_outlines(body, feeds)
    return feeds
