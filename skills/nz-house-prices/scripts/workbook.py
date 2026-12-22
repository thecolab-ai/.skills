"""Find, cache and read the ministry's property and sales workbook."""
from __future__ import annotations

import hashlib
import io
import json
import math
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
KEY_COLUMNS = ("stat_type", "area_type", "area", "period")
SERIES = {1: "Monthly", 3: "3-Month rolling", 12: "12-Month rolling"}
AREA_TYPES = {
    "national": "National",
    "region": "Region",
    "council": "Territorial Authority",
    "local-board": "Auckland Local Board",
}
PRICE_COLUMNS = ("residential_sales", "lower_quartile_sale_price", "median_sale_price", "upper_quartile_sale_price")
# --quartile value: (index, annual change, sales) columns.
INDEX_COLUMNS = {
    quartile: (f"house_price_index_{suffix}", f"annual_change_in_hpi_percent_{suffix}", f"residential_sales_used_for_HPI_{suffix}")
    for quartile, suffix in {"all": "all_quartiles", **{n: f"quartile_{n}" for n in "1234"}}.items()
}
# Everything the commands use: sheet -> (months in each series, figure columns). Only read_sheet() reads
# a sheet, and it checks all of this every time, so an edition is kept only if every command can use it.
SHEETS = {
    "Sales": ((1, 3, 12), PRICE_COLUMNS),
    "House Price Index": ((1, 3), tuple(name for names in INDEX_COLUMNS.values() for name in names)),
}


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


def still_there(path: Path, opened: os.stat_result) -> bool:
    """Whether path is still the file as it was when opened. Hashing takes a while, and it may be replaced or rewritten meanwhile."""
    now = os.lstat(path)
    return all(getattr(now, name) == getattr(opened, name) for name in ("st_dev", "st_ino", "st_size", "st_mtime_ns"))


def _digest(handle: Any) -> str:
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
        with book.open("rb") as handle:
            opened = os.fstat(handle.fileno())
            sha256 = _digest(handle)
            # Checked after hashing: either file may have been replaced meanwhile.
            record = json.loads(stamp.read_text(encoding="utf-8"))
            if (
                set(record) == {"writer", "folder", "url", "retrieved_at", "sha256"}
                and all(isinstance(value, str) for value in record.values())
                and (record["writer"], record["folder"]) == (WRITER, folder.name)
                and datetime.fromisoformat(record["retrieved_at"].replace("Z", "+00:00"))
                and record["sha256"] == sha256
                and still_there(book, opened)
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
    for sheet in SHEETS:
        read_sheet(io.BytesIO(body), sheet)
    root.mkdir(parents=True, exist_ok=True)
    saved = _save_edition(root, url, body, retrieved_at)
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


def year_before(period: str) -> str:
    return f"{int(period[:4]) - 1}{period[4:]}"


def annual_change(published: float | None, index: float | None, previous: float | None) -> tuple[float | None, str | None]:
    """Percent change on a year earlier, and whether it was published or calculated.

    The source column is headed "percent" but holds a fraction (0.041 is 4.1%), and
    it is blank for every annual fall. Skipping those blanks would hide falling prices.
    """
    calculated = index / previous - 1 if index is not None and previous else None
    if published is None:
        return (None, None) if calculated is None else (round(calculated * 100, 2), "calculated")
    if calculated is not None and abs(published - calculated) > 0.002:
        raise SourceChanged("published annual change no longer matches the index, so its unit may have changed")
    return round(published * 100, 2), "published"


def _figure(text: str | None, column: str) -> int | float | None:
    """A blank is None: the source leaves out figures from few sales. Anything else must be a usable number."""
    if text is None or not text.strip():
        return None
    value = float(text)
    if not math.isfinite(value) or ("sale_price" in column and value <= 0) or ("annual" not in column and value < 0):
        raise ValueError(f"{column} is {text}")
    return int(value) if value.is_integer() else value


def read_sheet(source: Path | io.BytesIO, sheet: str) -> list[dict[str, Any]]:
    """Every row of a sheet by header name: `period` as YYYY-MM, figures as numbers or None. Raises unless all of it is usable."""
    series, columns = SHEETS[sheet]
    needed = (*KEY_COLUMNS, *columns)
    rows: dict[tuple[str, ...], dict[str, Any]] = {}
    try:
        with zipfile.ZipFile(source) as book:
            raw_rows = _raw_rows(book, sheet)
            header = next(raw_rows, {})
            names = list(header.values())
            missing = [name for name in needed if names.count(name) != 1]
            if missing:
                raise SourceChanged(f"sheet '{sheet}' has no column(s) {', '.join(missing)}, or has them twice")
            for raw in raw_rows:
                cells = {header[column]: value for column, value in raw.items() if column in header}
                figures = {name: _figure(cells.get(name), name) for name in columns}
                if not cells.get("period") and all(value is None for value in figures.values()):
                    continue  # the source has a few label-only rows with no figures
                if not all(cells.get(name) for name in KEY_COLUMNS) or not cells["period"].isdigit():
                    raise SourceChanged(f"unreadable row in sheet '{sheet}'")
                key = (cells["stat_type"], cells["area_type"], cells["area"], excel_month(cells["period"]))
                if key in rows:
                    raise SourceChanged(f"sheet '{sheet}' has two rows for {', '.join(key)}")
                rows[key] = {**dict(zip(KEY_COLUMNS, key)), **figures}
    except (zipfile.BadZipFile, zlib.error, EOFError, ET.ParseError, IndexError, ValueError, OverflowError) as exc:
        raise SourceChanged(f"sheet '{sheet}' could not be read: {exc}") from exc
    for months in series:
        found = [row for row in rows.values() if row["stat_type"] == SERIES[months]]
        if not found:
            raise SourceChanged(f"sheet '{sheet}' has no '{SERIES[months]}' rows")
        empty = [name for name in columns if all(row[name] is None for row in found)]
        if empty:
            raise SourceChanged(f"sheet '{sheet}' has no '{SERIES[months]}' figures for {', '.join(empty)}")
    kinds, known = {row["area_type"] for row in rows.values()}, set(AREA_TYPES.values())
    if kinds - known and known - kinds:
        raise SourceChanged(f"sheet '{sheet}' has new area types ({', '.join(sorted(kinds - known))}) in place of {', '.join(sorted(known - kinds))}")
    if sheet == "House Price Index":
        for key, row in rows.items():
            previous = rows.get((*key[:3], year_before(key[3])), {})
            for index, change, _sales in INDEX_COLUMNS.values():
                annual_change(row[change], row[index], previous.get(index))
    return list(rows.values())
