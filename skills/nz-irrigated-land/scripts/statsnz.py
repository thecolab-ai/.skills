#!/usr/bin/env python3
"""Shared readers for Stats NZ pages, downloads and workbooks, plus the command-line wrapper.

Release pages on www.stats.govt.nz carry their content as JSON in ``div#pageViewData``. Editions
and download links are read from there and never built, because folder names and file names change.
Several Stats NZ skills ship this file; keep the copies identical.
"""
from __future__ import annotations

import argparse
import csv
import html
import io
import json
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
import zlib
from calendar import monthrange
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Iterable

from polite import CATALOGUE_TTL, FILE_TTL, Fetched, SourceError, fetch
from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

ORIGIN = "https://www.stats.govt.nz"
RELEASES_URL = ORIGIN + "/information-releases/"
HOSTS = frozenset({"www.stats.govt.nz"})
PUBLISHER = "Stats NZ"
LICENCE = "CC BY 4.0 unless otherwise stated (https://www.stats.govt.nz/about-us/copyright/). Attribute Stats NZ."
MAX_PART = 60_000_000
MONTH_NAMES = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]


# ---- text -------------------------------------------------------------------------------------

def clean(value: Any) -> str:
    """Plain text: tags dropped, entities decoded, soft hyphens and joiners removed, spaces collapsed."""
    text = html.unescape(re.sub(r"<[^>]+>", " ", str(value or "")))
    text = re.sub("[\u00ad\u200b\u2060\ufeff]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def fold(value: Any) -> str:
    """Comparison form: case, macrons, apostrophes, dashes, 'and'/'&' and punctuation do not matter."""
    text = re.sub("['\u2018\u2019\u02bb]", "", clean(value)).casefold().translate(str.maketrans("āēīōū", "aeiou")).replace("&", " and ")
    text = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", text)  # keep the point in 2.5, not in "E. coli"
    return re.sub(r"[^a-z0-9.%]+", " ", text).strip()


def choose(wanted: str, options: Iterable[str], what: str, url: str) -> list[str]:
    """Options matching a name: exact first, then every option holding all the words. No match is an input error."""
    listed = list(dict.fromkeys(options))
    key = fold(wanted)
    if not key:
        raise SourceError(2, f"supply a {what}", url)
    exact = [o for o in listed if fold(o) == key]
    if exact:
        return exact
    words = [w for w in key.split() if w not in {"and", "or", "of", "the", "in", "for", "a"}] or key.split()
    found = [o for o in listed if all(re.search(rf"(?:^| ){re.escape(w)}", fold(o)) for w in words)]
    if not found:
        shown = ", ".join(listed[:40]) + (f" and {len(listed) - 40} more" if len(listed) > 40 else "")
        raise SourceError(2, f"no {what} matches {wanted!r}. Published: {shown}", url)
    return found


# ---- pages ------------------------------------------------------------------------------------

@dataclass
class Page:
    url: str
    data: dict[str, Any]
    retrieved_at: str

    @property
    def title(self) -> str:
        return clean(self.data.get("Title"))

    @property
    def published(self) -> str | None:
        return nz_time(self.data.get("PageDate"))

    @property
    def blocks(self) -> list[dict[str, Any]]:
        return [b for b in self.data.get("PageBlocks") or [] if isinstance(b, dict)]

    def text(self) -> str:
        return "\n".join(b.get("Content") or "" for b in self.blocks)

    def documents(self) -> list[tuple[str, str]]:
        """(title, absolute URL) of every download block entry on the page."""
        out = []
        for block in self.blocks:
            for doc in block.get("BlockDocuments") or []:
                if doc.get("DocumentLink"):
                    out.append((clean(doc.get("Title")), urllib.parse.urljoin(ORIGIN, doc["DocumentLink"])))
        return out

    def document(self, include: str, exclude: str = r"(?!)") -> tuple[str, str]:
        """The one download whose title or file name matches. None or several is a schema failure."""
        found = [
            (t, u) for t, u in self.documents()
            if re.search(include, f"{t} {u.rsplit('/', 1)[-1]}", re.I) and not re.search(exclude, f"{t} {u.rsplit('/', 1)[-1]}", re.I)
        ]
        if len(found) != 1:
            raise SourceError(6, f"expected one download matching {include!r} on this page, found {len(found)}; the page has changed", self.url)
        return found[0]

    def graph(self, pattern: str) -> list[list[str]]:
        """Rows of the one chart table whose heading matches, as published in the page."""
        found = [
            b for b in self.blocks
            if b.get("ClassName") == "GraphTableBlock" and re.search(pattern, clean(f"{b.get('Title')} {b.get('GraphHeading')}"), re.I)
        ]
        series = [s for b in found for s in b.get("SeriesData") or [] if (s.get("GraphCsvData") or "").strip()]
        if len(found) != 1 or len(series) != 1:
            raise SourceError(6, f"expected one chart table matching {pattern!r} on this page; the page has changed", self.url)
        rows = [[clean(c) for c in r] for r in csv.reader(io.StringIO(series[0]["GraphCsvData"])) if any(c.strip() for c in r)]
        if len(rows) < 2 or any(len(r) != len(rows[0]) for r in rows):
            raise SourceError(6, f"chart table matching {pattern!r} is empty or uneven; the page has changed", self.url)
        return rows

    def headline(self) -> str | None:
        """The indicator's own one-sentence finding and period."""
        for block in self.blocks:
            if block.get("Description") and block.get("Period"):
                return f"{clean(block['Description'])} ({clean(block['Period'])})"
        return None

    def release(self) -> dict[str, Any]:
        info = {"title": self.title, "url": self.url, "published": self.published}
        upcoming = self.next_release()
        if upcoming:
            info["next_release"] = upcoming
        return info

    def next_release(self) -> str | None:
        for block in self.blocks:
            if re.search(r"next release", block.get("Title") or "", re.I):
                return re.sub(r"(?i)^next release\s+", "", clean(block.get("Content"))) or None
        return None

    def overdue(self) -> str | None:
        """A warning when the page's own next-release date has passed, so a newer edition may exist."""
        said = re.split(r"\breleased?\b", self.next_release() or "", maxsplit=1, flags=re.I)[-1]  # the title before it can hold a date too
        found = re.findall(r"(?:(\d{1,2}) )?(" + "|".join(MONTH_NAMES) + r") (\d{4})", said, re.I)
        quarter = re.search(r"(first|second|third|fourth) quarter of (\d{4})", said, re.I)
        if found:
            day, month, year = found[-1]
            number = MONTH_NAMES.index(month.lower()) + 1
        elif quarter:
            day, year = "", quarter[2]
            number = 3 * (["first", "second", "third", "fourth"].index(quarter[1].lower()) + 1)
        else:
            return None
        due = date(int(year), number, int(day) if day else monthrange(int(year), number)[1])
        if due < nztime.now().date():
            return f"Stats NZ said the next release was due by {due.isoformat()}, but this is still the newest edition it lists. These figures may be out of date."
        return None


def nz_time(raw: Any) -> str | None:
    """Stats NZ page times have no zone; they are New Zealand local time."""
    try:
        return datetime.strptime(str(raw), "%Y-%m-%d %H:%M:%S").replace(tzinfo=nztime.NZ).isoformat()
    except ValueError:
        return None


def parse_page(body: bytes, url: str, retrieved_at: str = "") -> Page:
    found = re.findall(r'<div id="pageViewData"[^>]*?data-value="([^"]*)"', body.decode("utf-8", "replace"))
    try:
        data = empty_page.no_error(json.loads(html.unescape(found[0]))) if len(found) == 1 else None
    except ValueError:
        data = None
    if not isinstance(data, dict) or not data.get("Title"):
        raise SourceError(6, "Stats NZ page has no readable embedded content; its layout has changed", url)
    return Page(url, data, retrieved_at)


def get(url: str, **options: Any) -> Fetched:
    """Paced, cached read. A missing page (404) or a redirect elsewhere means the source changed, not that it is down."""
    try:
        return fetch(url, allowed_hosts=HOSTS, same_page=True, **options)
    except nzfetch.WrongPage as exc:
        raise SourceError(6, f"Stats NZ answered with a different page: {exc}", url) from exc
    except SourceError as exc:
        if isinstance(exc.__cause__, nzfetch.UnexpectedReply):
            raise SourceError(6, f"Stats NZ no longer serves this address: {exc.__cause__}", url) from exc
        raise


def load_page(url: str, ttl: float = CATALOGUE_TTL) -> Page:
    item = get(url, ttl=ttl, timeout=40, accept="text/html", expect_json=False)
    return parse_page(item.body, url, item.retrieved_at)


def load_file(url: str) -> Fetched:
    return get(url, ttl=FILE_TTL, timeout=120)


@dataclass
class Edition:
    title: str
    url: str
    published: str | None


def listed(page: Page) -> list[Edition]:
    """Entries of a filtered list page, newest first. An empty list is a fault: every collection used has editions."""
    out = []
    for entry in page.data.get("PaginatedBlockPages") or []:
        if entry.get("Title") and entry.get("PageLink"):
            out.append(Edition(clean(entry["Title"]), urllib.parse.urljoin(ORIGIN, entry["PageLink"]), nz_time(entry.get("PageDate"))))
    if not out:
        raise SourceError(6, "Stats NZ release list came back empty; its layout or filter has changed", page.url)
    return out


def editions(collection_id: int, pattern: str) -> list[Edition]:
    """Newest 12 releases in one Stats NZ collection whose title fully matches *pattern*, newest first."""
    url = f"{RELEASES_URL}?dateFiltersID={collection_id}"
    page = load_page(url)
    for entry in page.data.get("PaginatedBlockPages") or []:
        if not isinstance(entry, dict):
            raise SourceError(6, "unreadable entry in Stats NZ release list", url)
        if re.fullmatch(pattern, clean(entry.get("Title")), re.I):
            if not entry.get("PageLink") or not nz_time(entry.get("PageDate")):
                raise SourceError(6, "newest matching Stats NZ release lacks a link or date", url)
            break
    found = [e for e in listed(page) if re.fullmatch(pattern, e.title, re.I)]
    if not found:
        raise SourceError(6, "Stats NZ lists no release with the expected title; its naming has changed", url)
    return sorted(found, key=lambda e: e.published or "", reverse=True)


def indicator(topic_id: int, name: str) -> Page:
    """The newest environmental indicator page titled '<name>: Data to YYYY', found through the indicator list for its topic."""
    base = f"{ORIGIN}/indicators/?categoryFiltersID=1625&topicFiltersID={topic_id}"
    for start in (0, 12, 24):
        url = base + (f"&start={start}" if start else "")
        listing = load_page(url)
        for entry in listing.data.get("PaginatedBlockPages") or []:
            if not isinstance(entry, dict) or (clean(entry.get("Title")).lower().startswith(name.lower() + ":")
                                               and not entry.get("PageLink")):
                raise SourceError(6, "Stats NZ indicator list has a missing entry or link", url)
        found = [e for e in listed(listing) if re.fullmatch(rf"{name}: Data to 20\d\d", e.title, re.I)]
        if found:
            return load_page(max(found, key=lambda e: (e.title[-4:], e.published or "")).url)
    raise SourceError(6, f"Stats NZ lists no '{name}: Data to YYYY' indicator; its naming has changed", base)


# ---- tables -----------------------------------------------------------------------------------

def read_csv(text: str, url: str, need: Iterable[str], skipped: list[str]) -> list[dict[str, str]]:
    """CSV rows as dictionaries, with stripped headings and values.

    An odd row is left out and named in *skipped*. A broken last row means a download cut short, which
    is a fault, as are missing columns and a file where more than one row in twenty is odd.
    """
    try:
        rows = [r for r in csv.reader(io.StringIO(text.lstrip("\ufeff"))) if any(c.strip() for c in r)]
    except csv.Error as exc:
        raise SourceError(6, f"Stats NZ table could not be read: {exc}", url) from exc
    head = [clean(c) for c in rows[0]] if rows else []
    missing = [n for n in need if n not in head]
    if missing or len(rows) < 2:
        raise SourceError(6, f"Stats NZ table has changed: missing {', '.join(missing) or 'all rows'}", url)
    odd = [r for r in rows[1:] if len(r) != len(head)]
    if len(rows[-1]) != len(head) or len(odd) * 20 > len(rows):
        raise SourceError(6, "Stats NZ table has broken rows, so the download may be cut short", url)
    skipped += [f"row with {len(r)} of {len(head)} columns: {clean(' '.join(r))[:80]}" for r in odd]
    return [dict(zip(head, (clean(c) for c in r))) for r in rows[1:] if len(r) == len(head)]


def decode(item: Fetched, url: str) -> str:
    try:
        return item.body.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            return item.body.decode("cp1252")
        except UnicodeDecodeError as exc:
            raise SourceError(6, "Stats NZ file has an unknown text encoding", url) from exc


def number(raw: Any) -> int | float | None:
    """A published number, or None for a blank or a marker such as C, S or ..  Never a guessed zero."""
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return raw
    text = str(raw if raw is not None else "").strip().replace(",", "").replace("\u2212", "-")
    if not re.fullmatch(r"-?(\d+\.?\d*|\.\d+)(e[+-]?\d+)?", text, re.I):
        return None
    value = float(text)
    return int(value) if value.is_integer() and "." not in text else value


NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


@dataclass
class Workbook:
    """Values from an XLSX file, by sheet, row number and column letter."""

    url: str
    archive: zipfile.ZipFile
    sheets: dict[str, str]
    strings: list[str]
    cache: dict[str, dict[int, dict[str, Any]]] = field(default_factory=dict)

    @classmethod
    def read(cls, body: bytes, url: str) -> "Workbook":
        try:
            archive = zipfile.ZipFile(io.BytesIO(body))
            links = {r.get("Id"): r.get("Target", "") for r in ET.fromstring(cls._part(archive, "xl/_rels/workbook.xml.rels"))}
            sheets = {}
            for sheet in ET.fromstring(cls._part(archive, "xl/workbook.xml")).iterfind("m:sheets/m:sheet", NS):
                target = links[sheet.get(REL)]
                sheets[clean(sheet.get("name"))] = target.lstrip("/") if target.startswith("/") else "xl/" + target
            strings = []
            if "xl/sharedStrings.xml" in archive.namelist():
                for item in ET.fromstring(cls._part(archive, "xl/sharedStrings.xml")).iterfind("m:si", NS):
                    strings.append(cls._text(item))
        except (zipfile.BadZipFile, zlib.error, KeyError, ET.ParseError, EOFError, ValueError) as exc:
            raise SourceError(6, f"Stats NZ workbook could not be opened: {exc}", url) from exc
        return cls(url, archive, sheets, strings)

    @staticmethod
    def _part(archive: zipfile.ZipFile, name: str) -> bytes:
        if archive.getinfo(name).file_size > MAX_PART:
            raise ValueError(f"{name} is larger than this skill reads")
        return archive.read(name)

    @staticmethod
    def _text(item: ET.Element) -> str:
        """Joined text. Superscript runs are footnote marks, kept apart as '(1)' so they never join a word or number."""
        out = "".join(t.text or "" for t in item.iterfind("m:t", NS))
        for run in item.iterfind("m:r", NS):
            text = "".join(t.text or "" for t in run.iterfind("m:t", NS))
            mark = run.find("m:rPr/m:vertAlign", NS)
            if mark is not None and mark.get("val") == "superscript" and re.fullmatch(r"\s*\d+(\s*,\s*\d+)*\s*", text):
                text = f"({text.strip()})"
            out += text
        return out

    def rows(self, sheet: str) -> dict[int, dict[str, Any]]:
        if sheet in self.cache:
            return self.cache[sheet]
        if sheet not in self.sheets:
            raise SourceError(6, f"Stats NZ workbook has no sheet {sheet!r}; its layout has changed", self.url)
        out: dict[int, dict[str, Any]] = {}
        try:
            for row in ET.fromstring(self._part(self.archive, self.sheets[sheet])).iterfind("m:sheetData/m:row", NS):
                cells = {}
                for cell in row.iterfind("m:c", NS):
                    kind, value = cell.get("t"), cell.findtext("m:v", None, NS)
                    if kind == "s" and value is not None:
                        got: Any = self.strings[int(value)]
                    elif kind == "inlineStr":
                        got = self._text(cell.find("m:is", NS))
                    elif kind in ("str", "e", "b") or value is None:
                        got = value
                    else:
                        got = number(value)
                    if isinstance(got, str):
                        got = clean(got)
                    if got not in (None, ""):
                        cells[re.sub(r"\d", "", cell.get("r", ""))] = got
                if cells:
                    out[int(row.get("r", "0"))] = cells
        except (zipfile.BadZipFile, zlib.error, KeyError, IndexError, ET.ParseError, EOFError, ValueError, AttributeError) as exc:
            raise SourceError(6, f"Stats NZ workbook sheet {sheet!r} could not be read: {exc}", self.url) from exc
        self.cache[sheet] = out
        return out


def column_index(letters: str) -> int:
    total = 0
    for letter in letters:
        total = total * 26 + ord(letter) - 64
    return total


# ---- command line -----------------------------------------------------------------------------

class ArgumentParser(argparse.ArgumentParser):
    def __init__(self, *args: Any, **kw: Any) -> None:
        super().__init__(*args, allow_abbrev=False, **kw)

    def error(self, message: str) -> None:
        raise SourceError(2, message, ORIGIN + "/")


def positive(text: str) -> int:
    if not re.fullmatch(r"[1-9]\d{0,4}", text):
        raise argparse.ArgumentTypeError("use a whole number from 1 to 99999")
    return int(text)


def meta_for(url: str, retrieved_at: str | None, latest_data: str | None = None, *, page: Page | None = None,
             skipped: Iterable[str] = (), newest: bool = True, **extra: Any) -> dict[str, Any]:
    """Provenance, plus the release page and an honest account of anything left out. *newest* is False for an older edition used on purpose."""
    meta: dict[str, Any] = provenance(url, PUBLISHER, licence=LICENCE, latest_data=latest_data, retrieved_at=retrieved_at)
    warnings = list(extra.pop("warnings", []))
    if page is not None:
        meta["release"] = page.release()
        late = page.overdue() if newest else None
        warnings += [late] if late else []
    meta.update({k: v for k, v in extra.items() if v is not None})
    left_out = list(skipped)
    if left_out:
        meta["complete"] = False
        meta["skipped_records"] = len(left_out)
        warnings.append(f"{len(left_out)} source records could not be read and are left out: " + "; ".join(left_out[:5]))
    meta["warnings"] = warnings
    return meta


def cut(rows: list[Any], limit: int | None) -> tuple[list[Any], dict[str, Any]]:
    """Apply --limit and say so. complete is False whenever a matching row is left out."""
    shown = rows if limit is None else rows[:limit]
    return shown, {"rows_found": len(rows), "rows_returned": len(shown), "complete": len(shown) == len(rows)}


def run(argv: list[str], build: Callable[[], argparse.ArgumentParser], source_url: str,
        show: Callable[[argparse.Namespace, dict[str, Any]], Iterable[str]]) -> int:
    """Parse, run args.run(args) -> envelope, print JSON or text, and return the exit code."""
    as_json = "--json" in argv
    try:
        args = build().parse_args(argv)
        payload = args.run(args)
    except SourceError as exc:
        url = exc.source_url if exc.source_url != ORIGIN + "/" else source_url
        payload = error_envelope(exc.code, exc.message, meta_for(url, None), retry_after=exc.retry_after)
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    elif "error" in payload:
        print(f"error: {payload['error']['message']}", file=sys.stderr)
    else:
        meta = payload["meta"]
        for line in show(args, payload):
            print(line)
        if not payload["results"]:
            print("No matching rows.")
        if meta.get("rows_returned") != meta.get("rows_found"):
            print(f"Partial: {meta['rows_returned']} of {meta['rows_found']} matching rows shown.")
        for note in meta.get("warnings", []):
            print(f"Warning: {note}")
        for note in meta.get("notes", []):
            print(f"Note: {note}")
        release = meta.get("release") or {}
        if release:
            print(f"Release: {release['title']}, published {release.get('published') or 'date not stated'}")
        print(f"Source: Stats NZ, {meta['source_url']} (data to {meta.get('latest_data', 'not stated')}; retrieved {meta['retrieved_at']})")
    return payload["error"]["code"] if "error" in payload else 0


def cell(value: Any, marker: Any = None) -> str:
    """Text for a value, or its published marker when there is no number."""
    if value is None:
        return str(marker) if marker not in (None, "") else "not published"
    return f"{value:,}" if isinstance(value, (int, float)) else str(value)


__all__ = [
    "ArgumentParser", "CATALOGUE_TTL", "Edition", "ORIGIN", "Page", "SourceError", "Workbook", "cell", "choose", "clean", "column_index", "cut",
    "decode", "editions", "fold", "indicator", "listed", "load_file", "load_page", "meta_for", "number", "nz_time", "parse_page", "positive", "read_csv",
    "result_envelope", "run",
]
