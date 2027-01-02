#!/usr/bin/env python3
"""Read Stats NZ release pages: the page data embedded in each one, and the files it links to."""
from __future__ import annotations

import io
import json
import re
import zipfile
from html.parser import HTMLParser
from xml.etree import ElementTree

import skillbase
from skillbase import Changed

SITE = "https://www.stats.govt.nz"
HOSTS = {"www.stats.govt.nz"}
CRAWL_DELAY = 10.0  # www.stats.govt.nz/robots.txt
SHEET = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
LINK = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


class _PageData(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.value: str | None = None

    def handle_starttag(self, tag, attrs) -> None:
        found = dict(attrs)
        if found.get("id") == "pageViewData":
            self.value = found.get("data-value")


def get(url: str, *, missing: str | None = None) -> bytes:
    return skillbase.fetch(url, HOSTS, gap=CRAWL_DELAY, missing=missing)


def page(url: str, *, missing: str | None = None) -> dict:
    """The JSON a stats.govt.nz page carries about itself."""
    parser = _PageData()
    parser.feed(get(url, missing=missing).decode("utf-8", "replace"))
    if not parser.value:
        raise Changed(f"no page data in {url}")
    data = json.loads(parser.value)
    if not isinstance(data, dict) or not data.get("Title"):
        raise Changed(f"unexpected page data in {url}")
    return data


def documents(data: dict) -> list[dict]:
    return [d for block in data.get("PageBlocks") or [] for d in block.get("BlockDocuments") or []]


def workbook(body: bytes) -> list[tuple[str, dict[tuple[int, str], str]]]:
    """Every sheet as (name, {(row, column letters): text}), in workbook order."""
    with zipfile.ZipFile(io.BytesIO(body)) as book:
        def tree(name: str):
            return ElementTree.fromstring(book.read(name))

        def words(node) -> str:
            return "".join(t.text or "" for t in node.iter(SHEET + "t"))

        shared = [words(item) for item in tree("xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in book.namelist() else []
        files = {r.get("Id"): r.get("Target") for r in tree("xl/_rels/workbook.xml.rels")}
        sheets = []
        for sheet in tree("xl/workbook.xml").iter(SHEET + "sheet"):
            target = files[sheet.get(LINK)].lstrip("/")
            cells = {}
            for cell in tree(target if target.startswith("xl/") else "xl/" + target).iter(SHEET + "c"):
                kind, value, inline = cell.get("t"), cell.find(SHEET + "v"), cell.find(SHEET + "is")
                if inline is not None:
                    text = words(inline)
                elif value is None or value.text is None:
                    continue
                else:
                    text = shared[int(value.text)] if kind == "s" else value.text
                column, row = re.fullmatch(r"([A-Z]+)(\d+)", cell.get("r")).groups()
                cells[int(row), column] = " ".join(text.split())
            sheets.append((sheet.get("name"), cells))
        return sheets
