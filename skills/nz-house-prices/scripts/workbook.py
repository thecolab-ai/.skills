"""Find, cache and read the ministry's property and sales workbook."""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sys
import tempfile
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))
import nzfetch  # noqa: E402

PAGE_URL = "https://www.hud.govt.nz/stats-and-insights/property-and-sales-statistics/about-the-dashboard"
HOSTS = {"www.hud.govt.nz"}
MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
MAX_PART_BYTES = 400 * 1024 * 1024
# Each cached edition is a folder: the workbook, and a record that proves who wrote it.
WRITER, PREFIX, WORKBOOK, RECORD = "nz-house-prices", "edition-", "workbook.xlsx", "record.json"
# What the commands read; an edition without it is never kept.
NEEDED = {"Sales": ("median_sale_price", "residential_sales"), "House Price Index": ("house_price_index_all_quartiles",)}
KEY_COLUMNS = ("stat_type", "area_type", "area", "period")
SERIES = {1: "Monthly", 3: "3-Month rolling", 12: "12-Month rolling"}


class SourceChanged(Exception):
    """The page or workbook no longer has the structure this reader needs."""


def fold(value: Any) -> str:
    """Compare names without case, macrons or repeated spaces."""
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", text).strip().casefold()


def current_workbook_url(page: str) -> str:
    links = {
        urllib.parse.urljoin(PAGE_URL, href.replace("&amp;", "&"))
        for href in re.findall(r'href="([^"]+)"', page)
        if re.search(r"property-and-sales[^/?]*\.xlsx(\?|$)", href, re.I)
    }
    if len(links) != 1:
        raise SourceChanged(f"expected one property and sales workbook linked from {PAGE_URL}, found {len(links)}")
    return links.pop()


def cache_dir() -> Path:
    root = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(root) / "nz-house-prices"


def _digest(path: Path) -> str:
    with path.open("rb") as handle:
        digest = hashlib.sha256()
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _owned(folder: Path) -> dict[str, str] | None:
    """The record of an edition folder this skill provably wrote and nobody changed, else None.

    Only such a folder may be used or removed. A copied, renamed, linked, edited or
    half-written one fails a check here and is left alone.
    """
    book, stamp = folder / WORKBOOK, folder / RECORD
    try:
        if any(path.is_symlink() for path in (folder, book, stamp)):
            return None
        record = json.loads(stamp.read_text(encoding="utf-8"))
        if (
            set(record) == {"writer", "folder", "url", "retrieved_at", "sha256"}
            and all(isinstance(value, str) for value in record.values())
            and (record["writer"], record["folder"]) == (WRITER, folder.name)
            and datetime.fromisoformat(record["retrieved_at"].replace("Z", "+00:00"))
            and record["sha256"] == _digest(book)
        ):
            return record
    except (OSError, ValueError, TypeError):
        pass
    return None


def _remove_edition(folder: Path) -> None:
    """Remove the two files written here, then the folder only if nothing else is in it."""
    try:
        (folder / WORKBOOK).unlink(missing_ok=True)
        (folder / RECORD).unlink(missing_ok=True)
        folder.rmdir()
    except OSError:
        pass


def _check_workbook(body: bytes, url: str) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as book:
            if any(info.file_size > MAX_PART_BYTES for info in book.infolist()):
                raise SourceChanged(f"{url} holds a part larger than expected")
            if "xl/workbook.xml" in book.namelist() and book.testzip() is None:
                return
    except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError):
        pass
    raise SourceChanged(f"{url} did not return an Excel workbook")


def _save_edition(root: Path, url: str, body: bytes, retrieved_at: str) -> Path:
    """Write into a new folder of our own, so nothing that exists is ever overwritten."""
    folder = Path(tempfile.mkdtemp(prefix=PREFIX, dir=root))
    record = {
        "writer": WRITER, "folder": folder.name, "url": url,
        "retrieved_at": retrieved_at, "sha256": hashlib.sha256(body).hexdigest(),
    }
    try:
        (folder / WORKBOOK).write_bytes(body)
        (folder / RECORD).write_text(json.dumps(record), encoding="utf-8")
        if _owned(folder) != record:
            raise OSError("the saved workbook does not match the download")
    except BaseException:
        _remove_edition(folder)
        raise
    return folder


def get_workbook() -> tuple[Path, str, str]:
    """Return (path, source URL, original retrieval time) for the edition linked today.

    The index page is read every time, so a new edition is picked up at once. The
    link carries a content token, so a cached copy is only used for the same edition.
    """
    url = current_workbook_url(nzfetch.fetch_text(PAGE_URL, timeout=30, allowed_hosts=HOSTS))
    root = cache_dir()
    for folder in sorted(root.glob(PREFIX + "*")):
        record = _owned(folder)
        if record and record["url"] == url:
            return folder / WORKBOOK, url, record["retrieved_at"]
    body, _content_type, _final = nzfetch.fetch_bytes(url, timeout=120, allowed_hosts=HOSTS)
    retrieved_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    _check_workbook(body, url)
    root.mkdir(parents=True, exist_ok=True)
    saved = _save_edition(root, url, body, retrieved_at)
    try:
        for sheet, columns in NEEDED.items():
            if not any(True for _row in read_sheet(saved / WORKBOOK, sheet, columns)):
                raise SourceChanged(f"sheet '{sheet}' has no figures")
    except BaseException:
        _remove_edition(saved)
        raise
    # Older editions go only now that the new one is checked and on disk.
    for folder in root.glob(PREFIX + "*"):
        record = _owned(folder)
        if record and record["url"] != url:
            _remove_edition(folder)
    return saved / WORKBOOK, url, retrieved_at


def _part(book: zipfile.ZipFile, name: str):
    try:
        info = book.getinfo(name)
    except KeyError as exc:
        raise SourceChanged(f"the workbook has no {name}") from exc
    if info.file_size > MAX_PART_BYTES:
        raise SourceChanged(f"{name} is larger than expected")
    return book.open(info)


def _shared_strings(book: zipfile.ZipFile) -> list[str]:
    strings = []
    with _part(book, "xl/sharedStrings.xml") as handle:
        for _event, element in ET.iterparse(handle):
            if element.tag == MAIN + "si":
                strings.append("".join(node.text or "" for node in element.iter(MAIN + "t")))
                element.clear()
    return strings


def _sheet_part(book: zipfile.ZipFile, sheet: str) -> str:
    with _part(book, "xl/_rels/workbook.xml.rels") as handle:
        targets = {rel.get("Id"): rel.get("Target") or "" for rel in ET.parse(handle).getroot()}
    with _part(book, "xl/workbook.xml") as handle:
        for node in ET.parse(handle).getroot().iter(MAIN + "sheet"):
            if node.get("name") == sheet:
                target = targets.get(node.get(REL_ID), "")
                return target.lstrip("/") if target.startswith("/") else "xl/" + target
    raise SourceChanged(f"the workbook has no sheet named '{sheet}'")


def _raw_rows(book: zipfile.ZipFile, sheet: str) -> Iterator[dict[str, str]]:
    """Yield {column letter: text}. Empty cells are absent, so position means nothing."""
    strings = _shared_strings(book)
    with _part(book, _sheet_part(book, sheet)) as handle:
        for _event, element in ET.iterparse(handle):
            if element.tag != MAIN + "row":
                continue
            row = {}
            for cell in element:
                value = cell.find(MAIN + "v")
                if value is None or value.text is None:
                    continue
                column = (cell.get("r") or "").rstrip("0123456789")
                if not column:
                    raise SourceChanged(f"a cell in '{sheet}' has no reference")
                row[column] = strings[int(value.text)] if cell.get("t") == "s" else value.text
            element.clear()
            yield row


def excel_month(serial: str) -> str:
    return (date(1899, 12, 30) + timedelta(days=int(serial))).strftime("%Y-%m")


def read_sheet(path: Path, sheet: str, columns: tuple[str, ...]) -> Iterator[dict[str, str]]:
    """Yield rows keyed by header name, with `period` as YYYY-MM."""
    try:
        with zipfile.ZipFile(path) as book:
            rows = _raw_rows(book, sheet)
            header = next(rows, {})
            missing = [name for name in (*KEY_COLUMNS, *columns) if name not in header.values()]
            if missing:
                raise SourceChanged(f"sheet '{sheet}' has no column(s) {', '.join(missing)}")
            for raw in rows:
                row = {header[column]: value for column, value in raw.items() if column in header}
                if not row.get("period"):
                    continue  # the source has a few label-only rows with no figures
                if not row["period"].isdigit() or not all(row.get(name) for name in KEY_COLUMNS):
                    raise SourceChanged(f"unreadable row in sheet '{sheet}'")
                row["period"] = excel_month(row["period"])
                yield row
    except (zipfile.BadZipFile, ET.ParseError, IndexError, ValueError) as exc:
        raise SourceChanged(f"sheet '{sheet}' could not be read: {exc}") from exc
