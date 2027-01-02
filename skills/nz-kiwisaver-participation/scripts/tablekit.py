#!/usr/bin/env python3
"""Download a published table once a day, read it, filter it and print it with its provenance.

Standard library only. Values are returned as printed at the source; nothing is added up here.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import re
import sys
import time
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
import zlib
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

FRESH = timedelta(hours=24)  # one download a day
KEEP = timedelta(days=30)  # a saved copy may stand in for a failed download, and says so
MAX_WAIT = 30  # seconds the CLI is willing to wait when asked to slow down
NUMBER = re.compile(r"-?(?:\d+(?:\.\d+)?|\.\d+)(?:[Ee][+-]?\d{1,3})?")


class InputError(ValueError):
    """The question cannot be answered as asked: exit 2."""


class SourceChanged(ValueError):
    """The source replied with something this skill cannot read safely: exit 6."""


# ---------------------------------------------------------------- fetching


@dataclass
class Copy:
    body: bytes
    retrieved_at: str
    warnings: list[str] = field(default_factory=list)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def stamp(when: datetime) -> str:
    return when.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def cache_dir(host: str) -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(base) / "thecolab-nz-tables" / host


def _saved(path: Path, now: datetime) -> tuple[Copy, timedelta] | None:
    try:
        when, _, packed = path.read_bytes().partition(b"\n")
        saved = datetime.fromisoformat(when.decode("ascii").replace("Z", "+00:00"))
        age = now - saved
        if age < timedelta(0):
            return None
        return Copy(gzip.decompress(packed), stamp(saved)), age
    except (OSError, EOFError, ValueError, TypeError, zlib.error):
        return None


def _save(path: Path, body: bytes, now: datetime) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(f".{os.getpid()}.part")
        part.write_bytes(stamp(now).encode("ascii") + b"\n" + gzip.compress(body, 5))
        os.replace(part, path)
    except OSError:
        pass  # a read-only home only costs another download


def _take_turn(folder: Path, gap: float) -> None:
    """Leave `gap` seconds between requests to one host, also between separate runs."""
    marker = folder / "last-request"
    try:
        passed = time.time() - marker.stat().st_mtime
    except OSError:
        passed = gap
    if 0 <= passed < gap:
        time.sleep(gap - passed)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        marker.touch()
    except OSError:
        pass


def fetch(url: str, host: str, check: Callable[[bytes], None], *, gap: float = 1, slow_down: float = 0,
          timeout: int = 45, max_bytes: int = 32_000_000) -> Copy:
    """The source's reply, from a copy under a day old or a new request.

    `slow_down` is for a host that answers HTTP 503 when asked too often: wait that long and ask again, twice at most.
    `check` must raise for a reply that is not the expected file, so that it is never saved.
    """
    folder = cache_dir(host)
    path = folder / (hashlib.sha256(url.encode()).hexdigest()[:32] + ".gz")
    saved = _saved(path, utc_now())
    if saved and saved[1] < FRESH:
        try:
            check(saved[0].body)
            return saved[0]
        except (SourceChanged, zipfile.BadZipFile):
            saved = None
    try:
        for attempt in (0, 1, 2):
            _take_turn(folder, gap)
            try:
                body, _, _ = nzfetch.fetch_bytes(url, timeout=timeout, max_bytes=max_bytes, allowed_hosts={host})
                break
            except nzfetch.FetchError as exc:
                asked = nzfetch.retry_seconds(exc.retry_after) if exc.retry_after else None
                wait = max(slow_down, asked or 0)
                if attempt == 2 or not slow_down or exc.status != 503 or wait > MAX_WAIT:
                    raise
                time.sleep(wait)
    except nzfetch.FetchError as exc:
        if saved and saved[1] <= KEEP:
            copy = saved[0]
            check(copy.body)
            copy.warnings.append(
                f"{host} could not be read just now ({nzfetch.error_text(exc)[:160]}). "
                f"This answer uses the copy retrieved at {copy.retrieved_at}.")
            return copy
        raise
    check(body)
    now = utc_now()
    _save(path, body, now)
    return Copy(body, stamp(now))


# ---------------------------------------------------------------- reading


def read_csv(body: bytes, columns: list[str], *, min_rows: int) -> list[dict[str, str]]:
    """Rows of a CSV that has at least `columns`. Extra columns are left in place."""
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SourceChanged(f"the download is not UTF-8 text: {exc}") from exc
    if text.lstrip()[:1] == "<":
        raise SourceChanged("the source sent a web page where a CSV file was expected")
    reader = csv.DictReader(io.StringIO(text, newline=""))
    missing = [name for name in columns if name not in (reader.fieldnames or [])]
    if missing:
        raise SourceChanged(f"the CSV no longer has the column(s): {', '.join(missing)}")
    try:
        rows = list(reader)
    except csv.Error as exc:
        raise SourceChanged(f"the CSV cannot be read: {exc}") from exc
    if len(rows) < min_rows:
        raise SourceChanged(f"the CSV has {len(rows)} rows where at least {min_rows} were expected, so it may be cut off")
    return rows


def column_number(letters: str) -> int:
    number = 0
    for letter in letters:
        number = number * 26 + ord(letter) - 64
    return number


class Workbook:
    """The visible cell values of an .xlsx file, as printed text keyed by (row, column)."""

    LINK = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"

    def __init__(self, body: bytes) -> None:
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(body))
            book = self._xml("xl/workbook.xml")
            props = book.find("{*}workbookPr")
            if props is not None and props.get("date1904", "0") not in ("0", "false"):
                raise SourceChanged("the workbook counts dates from 1904")
            links = {r.get("Id"): r.get("Target", "") for r in self._xml("xl/_rels/workbook.xml.rels")}
            self.sheets = {}
            for sheet in book.findall("{*}sheets/{*}sheet"):
                if sheet.get("state", "visible") == "visible":
                    target = links[sheet.get(self.LINK)]
                    self.sheets[sheet.get("name", "").strip()] = (
                        target.lstrip("/") if target.startswith("/") else "xl/" + target)
            names = self.zip.namelist()
            self.strings = ["".join(t.text or "" for t in item.iter() if t.tag.endswith("}t"))
                            for item in self._xml("xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in names else []
        except (zipfile.BadZipFile, KeyError, ET.ParseError, zlib.error, EOFError) as exc:
            raise SourceChanged(f"the workbook cannot be opened: {exc}") from exc

    def _xml(self, name: str) -> ET.Element:
        if self.zip.getinfo(name).file_size > 40_000_000:
            raise SourceChanged(f"{name} in the workbook is unexpectedly large")
        return ET.fromstring(self.zip.read(name))

    def sheet(self, name: str) -> dict[tuple[int, int], str]:
        found = [key for key in self.sheets if key.casefold() == name.strip().casefold()]
        if not found:
            raise SourceChanged(f"the workbook no longer has a visible sheet called {name!r}")
        try:
            root = self._xml(self.sheets[found[0]])
            cells: dict[tuple[int, int], str] = {}
            for cell in root.findall("{*}sheetData/{*}row/{*}c"):
                kind, value = cell.get("t", "n"), cell.findtext("{*}v")
                if kind == "inlineStr":
                    value = "".join(t.text or "" for t in cell.iter() if t.tag.endswith("}t"))
                elif kind == "s" and value is not None:
                    value = self.strings[int(value)]
                if value is None or not value.strip():
                    continue
                where = re.fullmatch(r"([A-Z]+)(\d+)", cell.get("r", ""))
                if not where:
                    raise SourceChanged("a cell in the workbook has no address")
                cells[int(where[2]), column_number(where[1])] = value.replace("\xa0", " ").strip()
            return cells
        except (KeyError, IndexError, ValueError, ET.ParseError, zipfile.BadZipFile, zlib.error, EOFError) as exc:
            if isinstance(exc, SourceChanged):
                raise
            raise SourceChanged(f"sheet {name!r} cannot be read: {exc}") from exc


def excel_date(value: str) -> date | None:
    """The date behind an Excel day number, or None."""
    try:
        days = float(value)
    except (TypeError, ValueError):
        return None
    return date(1899, 12, 30) + timedelta(days=int(days)) if 20000 < days < 80000 else None


def number(value: str | None) -> int | float | None:
    """A printed number, without the rounding noise that Excel stores (0.68399999999999994). None if it is not one."""
    text = (value or "").strip().replace(",", "")
    if not NUMBER.fullmatch(text):
        return None
    try:
        exact = Decimal(text)
    except InvalidOperation:
        return None
    if exact == exact.to_integral_value():
        return int(exact)
    return float(f"{exact:.12g}")


# ---------------------------------------------------------------- choosing


def plain(text: str) -> str:
    """Compare names without case, macrons or punctuation."""
    bare = "".join(c for c in unicodedata.normalize("NFKD", str(text)) if not unicodedata.combining(c))
    bare = re.sub(r"['\u2019\u02bb]", "", bare).replace("&", " and ")
    return re.sub(r"[^a-z0-9<>+$]+", " ", bare.casefold()).strip()


def choose(asked: str, names: dict[str, set[str]], flag: str, aliases: dict[str, str] | None = None,
           *, loose: bool = False) -> str:
    """The one published label meant by `asked`. `names` maps each label to its other published names.

    `loose` also accepts part of a label when only one label has it. Never use it for places:
    "Guinea" must not become "Papua New Guinea" because the plain name is absent.
    """
    want = plain(asked)
    if not want:
        raise InputError(f"{flag} {asked!r} has no letters or numbers in it")
    alias = {plain(k): v for k, v in (aliases or {}).items()}.get(want)
    if alias in names:
        return alias
    exact = [label for label in names if plain(label) == want]
    exact = exact or [label for label, others in names.items() if want in {plain(o) for o in others}]
    if len(exact) == 1:
        return exact[0]
    if exact:
        raise InputError(f"{flag} {asked!r} is published under several labels, so choose one: {listing(exact)}")
    near = [label for label in names if f" {want} " in f" {plain(label)} "]
    near = near or [label for label in names if len(want) >= 4 and want in plain(label)]
    if loose and len(near) == 1:
        return near[0]
    if near:
        raise InputError(f"{flag} {asked!r} is not a published label on its own. Labels that contain it: {listing(near)}")
    raise InputError(f"{flag} {asked!r} is not a published label. Published labels: {listing(names)}")


def listing(labels: Any, most: int = 45) -> str:
    labels = sorted(labels, key=plain)
    more = f"; and {len(labels) - most} more (see the options command)" if len(labels) > most else ""
    return "; ".join(labels[:most]) + more


# ---------------------------------------------------------------- answering


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def add_paging(parser: argparse.ArgumentParser, default: int = 100) -> None:
    parser.add_argument("--limit", type=int, default=default, help=f"rows to return, 1 to 1000 (default {default})")
    parser.add_argument("--offset", type=int, default=0, help="rows to skip, for the next page")


def page(rows: list[dict], args: argparse.Namespace, meta: dict) -> list[dict]:
    """One page of rows, with the counts that show whether it is all of them."""
    if not 1 <= args.limit <= 1000:
        raise InputError("--limit must be from 1 to 1000")
    if args.offset < 0:
        raise InputError("--offset cannot be negative")
    if args.offset and args.offset >= len(rows):
        raise InputError(f"--offset {args.offset} is past the end: {len(rows)} rows match")
    shown = rows[args.offset:args.offset + args.limit]
    meta.update(matching=len(rows), returned=len(shown), offset=args.offset,
                next_offset=args.offset + len(shown) if args.offset + len(shown) < len(rows) else None)
    if meta["next_offset"] is not None:
        partly(meta, f"{len(shown)} of {len(rows)} matching rows shown; continue with --offset {meta['next_offset']}")
    return shown


def partly(meta: dict, reason: str) -> None:
    meta["partial"] = True
    meta.setdefault("partial_reasons", []).append(reason)


def months_after(day: date, months: int) -> date:
    years, month = divmod(day.month - 1 + months, 12)
    return date(day.year + years, month + 1, 1)


def new_zealand_today() -> date:
    return datetime.now(NZ).date()


def base_meta(source_url: str, publisher: str, licence: str, copy: Copy | None = None, latest: str | None = None) -> dict:
    meta: dict[str, Any] = provenance(source_url, publisher, licence=licence, latest_data=latest,
                                      retrieved_at=copy.retrieved_at if copy else None)
    if copy:
        when = datetime.fromisoformat(copy.retrieved_at.replace("Z", "+00:00")).astimezone(NZ)
        meta["retrieved_at_nz"] = when.isoformat(timespec="seconds")
        meta["warnings"] = list(copy.warnings)
    meta["partial"] = False
    return meta


def show(payload: dict, columns: list[str] | Callable[[dict], str]) -> None:
    """Plain text for people. `columns` are the fields to print, or a function that writes the line for one row."""
    meta = payload["meta"]
    if meta.get("title"):
        print(meta["title"])
    for row in payload["results"]:
        cells = [columns(row)] if callable(columns) else []
        for name in () if callable(columns) else columns:
            value = row.get(name)
            if value in (None, "") and name != "value":
                continue
            if name == "value":
                value = f"{value:,}" if isinstance(value, (int, float)) else value
                value = "not published" if value is None else f"{value} {row.get('unit') or ''}".strip()
            cells.append(", ".join(map(str, value)) if isinstance(value, list) else str(value))
        print("  " + " | ".join(cells))
    if not payload["results"]:
        print("  No rows. " + meta.get("empty_reason", ""))
    for reason in meta.get("partial_reasons", []):
        print("PARTIAL:", reason)
    for warning in meta.get("warnings", []):
        print("WARNING:", warning)
    for note in meta.get("notes", []):
        print("Note:", note)
    if meta.get("latest_data"):
        print(f"Latest data: {meta['latest_data']}")
    print(f"Source: {meta['publisher']}, {meta['source_url']}")
    print(f"Licence: {meta.get('licence', 'not stated')}. Retrieved {meta['retrieved_at']} (UTC)")


def run(argv: list[str], build: Callable[[], argparse.ArgumentParser], answer: Callable[[argparse.Namespace], tuple[list, dict]],
        fallback_meta: Callable[[], dict], columns: list[str] | Callable[[dict], str]) -> int:
    """Parse, answer, print. Every failure becomes the documented error envelope and exit code."""
    as_json = "--json" in argv
    try:
        args = cli_args.parse(build(), argv)
        rows, meta = answer(args)
        payload = result_envelope(rows, meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), fallback_meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)) else 5
        busy = " The source limits how often it can be asked; try again in a minute." if exc.status == 503 else ""
        payload = error_envelope(code, f"network error: {nzfetch.error_text(exc)}{busy}" if code != 6 else str(exc),
                                 fallback_meta(), retry_after=nzfetch.wait_with(code, exc.retry_after))
    except (SourceChanged, nzfetch.WrongPage) as exc:
        payload = error_envelope(6, f"source schema changed: {exc}", fallback_meta())
    try:
        if as_json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        elif "error" in payload:
            print(f"error: {payload['error']['message']}", file=sys.stderr)
        else:
            show(payload, columns)
        sys.stdout.flush()
    except BrokenPipeError:  # the reader, such as `head`, has seen enough
        sys.stdout = open(os.devnull, "w")
    return payload.get("error", {}).get("code", 0)
