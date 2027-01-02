#!/usr/bin/env python3
"""Fetch one published table, read it, and answer with its provenance (stdlib only)."""
from __future__ import annotations

import argparse
import html
import io
import json
import posixpath
import re
import sys
import time
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

FIGURE = "figure.nz"
PAUSES = {FIGURE: 5.0}  # the Crawl-Delay in its robots.txt
TIMEOUT = 20
MAX_XML = 80_000_000
NULL_MARKS = {"", ".", "..", "...", "-", "–", "—", "n.a.", "n.a", "na", "n/a", "s", "c", "x", "*", "null"}
MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_last_request: dict[str, float] = {}


class Failure(Exception):
    """A failed answer with its exit code from docs/contracts.md."""

    def __init__(self, code: int, message: str, retry_after: str | None = None):
        super().__init__(message)
        self.code, self.retry_after = code, retry_after


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise Failure(2, message)


# --- fetching ---------------------------------------------------------------

def fetch(url: str) -> bytes:
    """One polite GET. A busy source (HTTP 502 to 504) is asked once more, later."""
    host = urllib.parse.urlsplit(url).hostname or ""
    pause = PAUSES.get(host, 1.0)
    for attempt in (1, 2):
        wait = _last_request.get(host, float("-inf")) + pause * attempt - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        try:
            return nzfetch.fetch_bytes(url, timeout=TIMEOUT, expect_json=False, allowed_hosts=(host,))[0]
        except nzfetch.RateLimited as exc:
            raise Failure(4, f"network error: rate_limited: {exc}", exc.retry_after) from exc
        except nzfetch.Blocked as exc:
            raise Failure(4, f"network error: blocked: {exc}", exc.retry_after) from exc
        except nzfetch.UnexpectedReply as exc:
            raise Failure(6, f"the source no longer serves this address: {exc}") from exc
        except nzfetch.FetchError as exc:
            if attempt == 1 and exc.status in (502, 503, 504) and not exc.limited:
                continue
            raise Failure(5, f"network error: upstream unavailable: {exc}", exc.retry_after) from exc
        finally:
            _last_request[host] = time.monotonic()
    raise AssertionError("unreachable")


def fetch_text(url: str) -> str:
    return fetch(url).decode("utf-8", "replace")


# --- finding the current edition on Figure.NZ ---------------------------------

def search_results(page: str) -> list[dict[str, Any]]:
    """The table entries that a Figure.NZ search page carries as JSON."""
    start = page.find("app.render_search_results(document.getElementById('search-results')")
    at = page.find("results: ", start) if start >= 0 else -1
    if at < 0:
        raise Failure(6, "source schema changed: the Figure.NZ search page has no result list")
    try:
        found = json.JSONDecoder().raw_decode(page, at + len("results: "))[0]
    except ValueError as exc:
        raise Failure(6, "source schema changed: the Figure.NZ result list is not JSON") from exc
    if not isinstance(found, list):
        raise Failure(6, "source schema changed: the Figure.NZ result list is not a list")
    # With no matching table the site answers with charts instead.
    return [item for item in found if isinstance(item, dict) and item.get("type") == "table"]


def release_date(text: Any) -> str | None:
    """'December 18, 2025' as 2025-12-18 and 'June 2026' as 2026-06; anything else as sent."""
    for form, out in (("%B %d, %Y", "%Y-%m-%d"), ("%B %Y", "%Y-%m")):
        try:
            return datetime.strptime(str(text), form).strftime(out)
        except ValueError:
            continue
    return str(text) if text else None


def figure_edition(query: str, title: str, provider: str, known: dict[str, str]) -> tuple[dict[str, Any], list[str]]:
    """Find the table that Figure.NZ lists now; `title` is a pattern without the year range.

    Figure.NZ lists only the current edition, but does not promise that a new one keeps its
    address. If the search cannot settle it, answer from the edition that was verified when
    this skill was written, and say so.
    """
    why = None
    try:
        page = fetch_text(f"https://{FIGURE}/search/?{urllib.parse.urlencode({'query': query, 'types': 't'})}")
        matches = [item for item in search_results(page)
                   if re.fullmatch(title, str(item.get("title") or "").strip())
                   and same((item.get("provider") or {}).get("name") or "") == same(provider)
                   and re.fullmatch(r"[A-Za-z0-9]{8,40}", str(item.get("url_slug") or ""))]
        if matches:
            def newest(item: dict[str, Any]) -> tuple[int, str]:
                years = [int(year) for year in re.findall(r"\b(?:19|20)\d\d\b", item["title"])]
                return max(years, default=0), release_date((item.get("dataset") or {}).get("date_released")) or ""
            best = max(matches, key=newest)
            dataset = best.get("dataset") or {}
            return {"title": best["title"].strip(), "table_url": f"https://{FIGURE}/table/{best['url_slug']}",
                    "dataset": dataset.get("name"), "released": release_date(dataset.get("date_released")),
                    "confirmed_current": True}, []
        why = "its search no longer lists a table with this title"
    except Failure as exc:
        if exc.code == 4:
            raise
        why = str(exc)
    return ({**known, "confirmed_current": False},
            [f"Could not confirm that this is the newest edition on Figure.NZ ({why}). "
             f"The figures are from the edition known to this skill, released {known['released']}."])


def figure_workbook(edition: dict[str, Any]) -> "Workbook":
    return Workbook(fetch(edition["table_url"] + "/download-source-dataset"))


def linked_file(page_url: str, pattern: str, known: str) -> tuple[str, str, list[str]]:
    """(file address, page text, warnings): the newest link on an agency's page whose address fits.

    Files move when a new edition comes out, so the page decides. If it cannot be read, answer
    from the file that was verified when this skill was written, and say so.
    """
    text = ""
    try:
        text = fetch_text(page_url)
        links = [html.unescape(next(part for part in found if part))
                 for found in re.findall(r"""href\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s>"']+))""", text)]
        host = urllib.parse.urlsplit(page_url).hostname
        fits = [link for link in dict.fromkeys(urllib.parse.urljoin(page_url, link) for link in links)
                if urllib.parse.urlsplit(link).hostname == host and re.search(pattern, link, re.I)]
        if fits:
            def newest(link: str) -> int:
                return max((int(year) for year in re.findall(r"(?<!\d)20\d\d(?!\d)", link.split("?")[0])), default=0)
            return max(fits, key=newest), text, []
        why = "its page no longer links to a file with this name"
    except Failure as exc:
        if exc.code == 4:
            raise
        why = str(exc)
    return known, text, [f"Could not confirm that this is the newest file ({why}). The figures are from the file known to this skill."]


# --- reading workbooks --------------------------------------------------------

class Workbook:
    """The cells of an .xlsx file, whatever its file name says. Sheets are read when asked for."""

    def __init__(self, body: bytes):
        try:
            self._zip = zipfile.ZipFile(io.BytesIO(body))
            self._strings: list[str] = []
            if "xl/sharedStrings.xml" in self._zip.namelist():
                for item in self._xml("xl/sharedStrings.xml").iter(MAIN + "si"):
                    self._strings.append(_plain(item))
            targets = {rel.get("Id"): rel.get("Target") or "" for rel in self._xml("xl/_rels/workbook.xml.rels")}
            self._sheets: dict[str, str] = {}
            for sheet in self._xml("xl/workbook.xml").iter(MAIN + "sheet"):
                target = targets.get(sheet.get(REL_ID), "")
                path = target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/" + target)
                self._sheets[(sheet.get("name") or "").strip()] = path
        except (zipfile.BadZipFile, KeyError, ET.ParseError) as exc:
            raise Failure(6, f"source schema changed: the download is not a readable workbook ({exc})") from exc
        if not self._sheets:
            raise Failure(6, "source schema changed: the workbook has no sheets")

    @property
    def names(self) -> list[str]:
        return list(self._sheets)

    def _xml(self, name: str) -> ET.Element:
        if self._zip.getinfo(name).file_size > MAX_XML:
            raise Failure(6, f"source schema changed: {name} in the workbook is unexpectedly large")
        return ET.fromstring(self._zip.read(name))

    def find(self, pattern: str) -> str:
        names = [name for name in self._sheets if re.fullmatch(pattern, name, re.I)]
        if len(names) != 1:
            raise Failure(6, f"source schema changed: expected one sheet like {pattern!r}, found {len(names)}; "
                             f"the workbook has: {', '.join(self._sheets)[:400]}")
        return names[0]

    def sheet(self, pattern: str) -> dict[int, dict[str, Any]]:
        """{row number: {column letters: str or number}} without empty cells."""
        name = self.find(pattern)
        rows: dict[int, dict[str, Any]] = {}
        try:
            for row in self._xml(self._sheets[name]).iter(MAIN + "row"):
                cells: dict[str, Any] = {}
                for cell in row.findall(MAIN + "c"):
                    value = self._value(cell)
                    if value is not None and value != "":
                        cells[re.match(r"[A-Z]+", cell.get("r") or "")[0]] = value  # type: ignore[index]
                if cells:
                    rows[int(row.get("r") or 0)] = cells
        except (KeyError, IndexError, TypeError, ValueError, ET.ParseError) as exc:
            raise Failure(6, f"source schema changed: sheet {name!r} cannot be read ({exc})") from exc
        if not rows:
            raise Failure(6, f"source schema changed: sheet {name!r} is empty")
        return rows

    def _value(self, cell: ET.Element) -> Any:
        kind, value = cell.get("t"), cell.find(MAIN + "v")
        if kind == "inlineStr":
            return _plain(cell).strip()
        if value is None or value.text is None:
            return None
        if kind == "s":
            return self._strings[int(value.text)].strip()
        if kind in ("str", "e", "b"):
            return value.text.strip()
        return float(value.text)


def _plain(element: ET.Element) -> str:
    """The text of a string item without its phonetic hints."""
    parts: list[str] = []
    for child in element:
        if child.tag == MAIN + "t":
            parts.append(child.text or "")
        elif child.tag in (MAIN + "r", MAIN + "is"):
            parts.append(_plain(child))
    return "".join(parts)


def column(index: int) -> str:
    """0 is A, 26 is AA."""
    letters = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        letters = chr(65 + rest) + letters
    return letters


def column_index(letters: str) -> int:
    total = 0
    for letter in letters:
        total = total * 26 + ord(letter) - 64
    return total - 1


def in_order(cells: dict[str, Any]) -> list[tuple[str, Any]]:
    return sorted(cells.items(), key=lambda item: column_index(item[0]))


class Reader:
    """Turns cells into values, and keeps count of the odd ones it leaves out."""

    def __init__(self) -> None:
        self.skipped: list[dict[str, str]] = []

    def skip(self, where: str, reason: str) -> None:
        self.skipped.append({"record": where, "reason": reason})

    def number(self, where: str, raw: Any) -> tuple[Any, str | None] | None:
        """(value, note), or None when the cell is odd. A gap in the source is a None value with a note."""
        if raw is None:
            return None, "blank in the source"
        if isinstance(raw, str):
            text = raw.replace("\xa0", " ").strip()
            if text.casefold() in NULL_MARKS:
                return None, f"the source shows {text!r}"
            if not re.fullmatch(r"-?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?", text):
                self.skip(where, f"not a number: {text[:60]!r}")
                return None
            raw = float(text.replace(",", ""))
        return tidy(raw), None


def tidy(number: float) -> int | float:
    """Drop floating-point noise and a needless .0."""
    number = round(number, 9)
    return int(number) if number == int(number) else number


# --- names and years ----------------------------------------------------------

def same(text: str) -> str:
    """A name without case, macrons and punctuation, for comparing."""
    bare = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9$+<>]+", " ", bare.casefold().replace("&", " and ").replace("'", "").replace("’", "")).split())


PARTS = {"north", "south", "east", "west", "northern", "southern", "eastern", "western", "central", "upper", "lower"}


def pick(options: list[str], asked: str, what: str, aliases: dict[str, str] | None = None) -> str:
    """The one option that is meant. An unknown or ambiguous name is an error, never 'no data'."""
    options = list(dict.fromkeys(options))
    wanted = same(asked)
    for alias, name in (aliases or {}).items():
        if same(alias) == wanted and name in options:
            return name
    exact = [name for name in options if same(name) == wanted]
    if len(exact) == 1:
        return exact[0]
    words = set(wanted.split())
    close = [name for name in options if words and words <= set(same(name).split())]
    if len(close) == 1:
        # 'Taranaki' is not 'South Taranaki': a part of a place is not the place.
        if (set(same(close[0]).split()) - words) & PARTS:
            raise Failure(2, f"unknown {what} {asked!r}; the nearest name in the source is {close[0]!r}, which is only a part of it")
        return close[0]
    if len(close) > 1:
        raise Failure(2, f"{what} {asked!r} is ambiguous; choose one of: {'; '.join(close[:40])}")
    shown = "; ".join(options[:100])
    raise Failure(2, f"unknown {what} {asked!r}; the source has: {shown}")


def year_label(text: Any) -> int | None:
    """The year in which a period ends: 2025/2026, 2025-26, 2025/26 or a plain 2026 are all 2026."""
    if isinstance(text, float):
        return int(text) if text == int(text) and 1900 < text < 2100 else None
    match = re.fullmatch(r"((?:19|20)\d\d)(?:\s*[/–-]\s*(\d\d|(?:19|20)\d\d))?", str(text).strip())
    if not match:
        return None
    first, second = int(match[1]), match[2]
    if second is None:
        return first
    return first + 1 if second == str(first + 1)[-len(second):] else None


def excel_date(serial: Any) -> date | None:
    if not isinstance(serial, float) or not 20000 < serial < 80000:
        return None
    return date.fromordinal(date(1899, 12, 30).toordinal() + int(serial))


def add_years(parser: argparse.ArgumentParser, period: str) -> None:
    parser.add_argument("--year", help=f"one {period}, named by the year it ends in (2025, 2024/25); default: the latest")
    parser.add_argument("--from", dest="from_year", help="first year of a range; alone it runs to the latest year")
    parser.add_argument("--to", dest="to_year", help="last year of a range")


def choose_years(args: argparse.Namespace, available: list[int]) -> list[int]:
    """The years asked for, all published; the latest when none is asked for."""
    if not available:
        raise Failure(6, "source schema changed: no years found in the table")
    first, last = min(available), max(available)

    def read(text: str, flag: str) -> int:
        year = year_label(text)
        if year is None:
            raise Failure(2, f"{flag} must be a year such as 2025 or 2024/25, not {text!r}")
        if not first <= year <= last:
            raise Failure(2, f"{flag} {text} is not published here; the table covers {first} to {last}")
        return year

    if args.year is not None:
        if args.from_year is not None or args.to_year is not None:
            raise Failure(2, "use --year for one year, or --from and --to for a range, not both")
        chosen = [read(args.year, "--year")]
    elif args.from_year is not None or args.to_year is not None:
        start = read(args.from_year, "--from") if args.from_year is not None else first
        end = read(args.to_year, "--to") if args.to_year is not None else last
        if start > end:
            raise Failure(2, "--from is after --to")
        chosen = list(range(start, end + 1))
    else:
        chosen = [last]
    missing = [year for year in chosen if year not in available]
    if missing:
        raise Failure(2, f"not published here: {', '.join(map(str, missing))}")
    return chosen


# --- answering ----------------------------------------------------------------

class Answer:
    """What a command found: the records, how to print one, and where they come from."""

    def __init__(self, records: list[dict[str, Any]], line: Callable[[dict[str, Any]], str], *, source_url: str,
                 publisher: str, licence: str, latest_data: str, warnings: list[str] | None = None,
                 skipped: list[dict[str, str]] | None = None, notes: list[str] | None = None, **facts: Any):
        self.records, self.line = records, line
        meta: dict[str, Any] = dict(provenance(source_url, publisher, licence=licence, latest_data=latest_data))
        meta.update({key: value for key, value in facts.items() if value is not None})
        warnings = list(warnings or [])
        if skipped and not records:
            raise Failure(6, "source schema changed: none of the requested values could be read")
        if skipped:
            meta["partial"] = True
            meta["skipped"] = {"count": len(skipped), "records": skipped[:10]}
            warnings.append(f"Partial answer: {len(skipped)} odd record(s) in the source were left out.")
        meta["warnings"] = warnings
        if notes:
            meta["notes"] = notes
        self.meta = meta


def overdue(period_end: date, days: int, where: str) -> list[str]:
    """A warning when a later release is due, so old figures are not taken for current ones."""
    age = (nztime.now().date() - period_end).days
    if age <= days:
        return []
    return [f"These figures end at {long_date(period_end)}, {round(age / 30.44)} months ago. "
            f"A later release is due or may already be out: check {where}"]


def long_date(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


def show(value: Any) -> str:
    return "not published" if value is None else f"{value:,}" if isinstance(value, (int, float)) else str(value)


def run(argv: list[str] | None, parser: argparse.ArgumentParser, handler: Callable[[argparse.Namespace], Answer],
        source_url: str, publisher: str) -> int:
    argv = sys.argv[1:] if argv is None else argv
    as_json = "--json" in argv
    try:
        answer = handler(cli_args.parse(parser, argv))
    except Failure as exc:
        if as_json:
            print(json.dumps(error_envelope(exc.code, str(exc), provenance(source_url, publisher), retry_after=exc.retry_after),
                             indent=2, ensure_ascii=False))
        else:
            wait = f" (retry after: {exc.retry_after})" if exc.retry_after else ""
            print(f"error: {exc}{wait}", file=sys.stderr)
        return exc.code
    if as_json:
        print(json.dumps(result_envelope(answer.records, answer.meta), indent=2, ensure_ascii=False))
        return 0
    meta = answer.meta
    for record in answer.records:
        print(answer.line(record))
    if not answer.records:
        print("No records match in the published table.")
    print()
    for warning in meta["warnings"]:
        print(f"Warning: {warning}")
    for note in meta.get("notes", []):
        print(f"Note: {note}")
    retrieved = datetime.fromisoformat(meta["retrieved_at"].replace("Z", "+00:00")).astimezone(nztime.NZ)
    released = f"; released {meta['released']}" if meta.get("released") else ""
    print(f"Data: {meta['latest_data']}{released}")
    print(f"Source: {meta['publisher']}, {meta['source_url']} ({meta['licence']})")
    print(f"Retrieved: {long_date(retrieved.date())} {retrieved:%H:%M} {retrieved.tzname()}")
    return 0
