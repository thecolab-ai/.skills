#!/usr/bin/env python3
"""Find, download and read official statistics workbooks republished by Figure.NZ.

Figure.NZ lists only the current edition of each table and gives a new edition a new address, so every answer
starts by looking the table up by title. The checked address is the fallback, and the answer says when it was used.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sys
import tempfile
import time
import unicodedata
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402

from provenance import error_envelope, provenance, result_envelope  # noqa: E402
from workbook import Workbook, WorkbookError  # noqa: E402

HOST = "figure.nz"
ROOT = "https://figure.nz/"
LICENCE = "Creative Commons Attribution 4.0 International; credit the original publisher and Figure.NZ"
CRAWL_DELAY = 5.0  # figure.nz/robots.txt, seconds between requests
CACHE_SECONDS = 24 * 3600
ATTEMPTS = 3
YEAR = re.compile(r"(?:19|20)\d\d")
DASHES = str.maketrans({"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2212": "-"})


class SkillError(Exception):
    """A failure with a repository exit code."""

    def __init__(self, code: int, message: str, retry_after: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise SkillError(2, message)


# ---------------------------------------------------------------- fetching


def _cache_root() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "thecolab-skills" / "figure-nz"


def _write(path: Path, body: bytes) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            handle.write(body)
        os.replace(handle.name, path)
    except OSError:
        pass  # the cache only saves requests


def _pace() -> None:
    """Leave the crawl delay between requests, also across commands."""
    stamp = _cache_root() / "last-request"
    try:
        wait = CRAWL_DELAY - (time.time() - stamp.stat().st_mtime)
    except OSError:
        wait = 0.0
    if 0 < wait <= CRAWL_DELAY:
        time.sleep(wait)
    _write(stamp, b"")


def fetch_url(url: str) -> bytes:
    """GET one page, retrying Figure.NZ's passing 503 replies, with every failure typed."""
    for attempt in range(1, ATTEMPTS + 1):
        _pace()
        try:
            return nzfetch.fetch_bytes(url, timeout=30, allowed_hosts={HOST}, expect_json=False, same_page=True)[0]
        except nzfetch.RateLimited as exc:
            raise SkillError(4, f"network error: rate limited: {exc}", exc.retry_after) from exc
        except nzfetch.Blocked as exc:
            raise SkillError(4, f"network error: blocked: {exc}") from exc
        except nzfetch.WrongPage as exc:
            raise SkillError(6, f"source schema changed: {url} now leads to another page") from exc
        except nzfetch.UnexpectedReply as exc:
            raise SkillError(6, f"source schema changed: {exc}") from exc
        except nzfetch.FetchError as exc:
            if exc.status == 503 and exc.retry_after is None and attempt < ATTEMPTS:
                continue
            raise SkillError(5, f"network error: {exc}", exc.retry_after) from exc
    raise AssertionError("unreachable")


def now() -> datetime:
    return datetime.now(timezone.utc)


def stamp(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def load(url: str, parse: Callable[[bytes], Any]) -> tuple[Any, str]:
    """Return (parsed content, retrieval time). Only content that parsed is kept, for a day."""
    path = _cache_root() / hashlib.sha256(url.encode()).hexdigest()
    try:
        head, body = path.read_bytes().split(b"\n", 1)
        saved = json.loads(head)
        age = (now() - datetime.fromisoformat(saved["retrieved_at"].replace("Z", "+00:00"))).total_seconds()
        if 0 <= age < CACHE_SECONDS and hashlib.sha256(body).hexdigest() == saved["sha256"]:
            return parse(body), saved["retrieved_at"]
    except (OSError, ValueError, KeyError, TypeError, SkillError):
        pass
    body = fetch_url(url)
    retrieved = stamp(now())
    parsed = parse(body)
    head = json.dumps({"retrieved_at": retrieved, "sha256": hashlib.sha256(body).hexdigest(), "url": url}).encode()
    _write(path, head + b"\n" + body)
    return parsed, retrieved


# ---------------------------------------------------------------- finding the current edition


@dataclass(frozen=True)
class Table:
    """A Figure.NZ table: how to find its current edition, and the address checked last."""

    query: str
    title: str  # regular expression for the whole title
    provider: str
    slug: str


def search_results(body: bytes) -> list[dict[str, Any]]:
    """Read the result list that Figure.NZ embeds in its search page."""
    page = body.decode("utf-8", "replace")
    found = re.search(r"render_search_results\(.{0,200}?results:\s*(?=\[)", page, re.S)
    if not found:
        raise SkillError(6, "source schema changed: the Figure.NZ search page has no result list")
    try:
        results = json.JSONDecoder().raw_decode(page[found.end():])[0]
    except ValueError as exc:
        raise SkillError(6, "source schema changed: the Figure.NZ search result list cannot be read") from exc
    return [item for item in results if isinstance(item, dict)]


def newest_edition(table: Table, meta: dict[str, Any]) -> str:
    """Address of the current edition. Falls back to the checked one, and says so."""
    url = f"{ROOT}search/?{urlencode({'query': table.query, 'types': 't'})}"
    slug, reason = "", "it is no longer listed under its known title"
    try:
        for item in load(url, search_results)[0]:
            title = " ".join(html.unescape(str(item.get("title", ""))).translate(DASHES).split())
            if not re.fullmatch(table.title, title) or (item.get("provider") or {}).get("name") != table.provider:
                continue
            found = str(item.get("url_slug", ""))
            years = [int(year) for year in YEAR.findall(title)]
            if re.fullmatch(r"[A-Za-z0-9]{16}", found) and (not slug or max(years, default=0) > newest):
                slug, newest = found, max(years, default=0)
                dataset = item.get("dataset") or {}
                meta["edition"] = str(dataset.get("name") or title)
                if dataset.get("date_released"):
                    meta["released"] = str(dataset["date_released"])
                page = (dataset.get("metadata") or {}).get("source_webpage")
                if page:
                    meta["original_source"] = str(page)
    except SkillError as exc:
        reason = str(exc)
    if not slug:
        slug = table.slug
        warn(meta, f"Could not confirm this is the newest edition ({reason}); used the last checked address.")
    return slug


def open_workbook(table: Table, meta: dict[str, Any], read: Callable[[Workbook], Any]) -> Any:
    """Download the current edition's original workbook and hand it to read()."""
    slug = newest_edition(table, meta)
    meta["source_url"] = f"{ROOT}table/{slug}"
    meta["download_url"] = f"{ROOT}table/{slug}/download-source-dataset"

    def parse(body: bytes) -> Any:
        try:
            return read(Workbook(body))
        except WorkbookError as exc:
            raise SkillError(6, f"source schema changed: {exc}") from exc

    result, meta["retrieved_at"] = load(meta["download_url"], parse)
    return result


# ---------------------------------------------------------------- reading sheets


@dataclass
class Grid:
    """Rows of labels against a run of periods (or other headings)."""

    headings: list[str]
    columns: dict[int, str]  # column number -> heading
    rows: list[tuple[tuple[str, ...], dict[int, object]]]

    @property
    def periods(self) -> list[str]:
        return list(self.columns.values())


def text(value: object) -> str:
    return "" if value is None else " ".join(str(value).split())


def grid(
    rows: Iterable[tuple[int, dict[int, object]]],
    heading: re.Pattern[str],
    what: str,
    *,
    labels: int | None = None,
    until: re.Pattern[str] | None = None,
) -> Grid:
    """Read one cross-table: a line of headings that match, then rows until a gap.

    The label columns are those left of the first matching heading. A blank label repeats the one above, unless a
    column to its left has changed. A row with labels but no values is kept, because the source leaves it blank.
    """
    table: Grid | None = None
    first = last = 0
    current: list[str] = []
    label_columns: list[int] = []
    for number, cells in rows:
        if table is None:
            hits = [column for column in sorted(cells) if heading.fullmatch(text(cells[column]))]
            if not hits:
                continue
            columns = {}
            for column in range(hits[0], max(cells) + 1):
                if column not in hits or text(cells[column]) in columns.values():
                    break  # a gap, or a second run of the same periods, such as percentages beside counts
                columns[column] = text(cells[column])
            count = labels or hits[0] - 1
            label_columns = list(range(hits[0] - count, hits[0]))
            if not label_columns or label_columns[0] < 1:
                raise SkillError(6, f"source schema changed: {what} has no label column")
            table = Grid([text(cells.get(column)) for column in label_columns], columns, [])
            first = last = number
            current = [""] * len(label_columns)
            continue
        inside = {column: value for column, value in cells.items() if label_columns[0] <= column <= max(table.columns)}
        if not inside or number != last + 1:
            if table.rows or number > first + 2:
                break
            if not inside:
                continue
        last = number
        if until and any(until.search(text(cells.get(column))) for column in label_columns):
            break
        for index, column in enumerate(label_columns):
            if text(cells.get(column)):
                current[index] = text(cells[column])
                current[index + 1:] = [""] * (len(current) - index - 1)
        values = {column: cells[column] for column in table.columns if column in cells}
        table.rows.append((tuple(current), values))
    if table is None or not any(values for _, values in table.rows):
        raise SkillError(6, f"source schema changed: {what} has no readable table")
    return table


def number(value: object, reasons: dict[str, str] | None = None, blank: str = "left blank by the source") -> tuple[int | float | None, str | None]:
    """(value, None) or (None, why there is no value). Never turns a gap into zero."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return (value if isinstance(value, int) else round(value, 6)), None
    raw = text(value)
    if not raw:
        return None, f"{blank}; not a zero"
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+|-?\d+(\.\d+)?", raw):
        plain = float(raw.replace(",", ""))
        return (int(plain) if plain.is_integer() else plain), None
    return None, (reasons or {}).get(raw, f"shown as {raw!r} by the source") + "; not a zero"


# ---------------------------------------------------------------- choosing names and periods


def fold(value: object) -> str:
    """Case-, macron-, apostrophe- and spacing-insensitive form of a label."""
    plain = unicodedata.normalize("NFKD", str(value))
    plain = "".join(char for char in plain if not unicodedata.combining(char))
    plain = re.sub(r"['\u2018\u2019\u02bb\u02bc`]", "", plain.lower()).replace("&", " and ")
    return " ".join(re.sub(r"[^a-z0-9+]+", " ", plain).split())


def match_name(
    wanted: str,
    names: Iterable[str],
    what: str,
    *,
    aliases: dict[str, str] | None = None,
    also: Callable[[str], Iterable[str]] = lambda name: (),
    first_words: bool = True,
) -> str:
    """Resolve a name to exactly one source label, or fail and offer the choices.

    Accepts the whole label, or with first_words its first whole words when only one label starts that way.
    """
    choices = list(dict.fromkeys(names))
    key = fold(wanted)
    if not key:
        raise SkillError(2, f"{what} must not be empty")
    alias = next((target for name, target in (aliases or {}).items() if fold(name) == key), None)
    if alias in choices:
        return str(alias)
    key = fold(alias) if alias else key
    known = {name: {fold(name), *map(fold, also(name))} for name in choices}
    tests: list[Callable[[str], bool]] = [lambda form: form == key]
    if first_words:
        tests.append(lambda form: form.startswith(key + " "))
    for test in tests:
        hits = [name for name in choices if any(test(form) for form in known[name])]
        if len(hits) == 1:
            return hits[0]
        if hits:
            raise SkillError(2, f"{what} {wanted!r} fits more than one: {'; '.join(hits)}")
    near = [name for name in choices if any(key in form or form in key for form in known[name])]
    if near:
        raise SkillError(2, f"unknown {what} {wanted!r}. Similar names: {'; '.join(near[:20])}")
    listed = "; ".join(choices[:100]) + (f"; and {len(choices) - 100} more" if len(choices) > 100 else "")
    raise SkillError(2, f"unknown {what} {wanted!r}. Choose from: {listed}")


def pick_years(wanted: str | None, years: dict[int, Any], what: str = "year", *, financial: bool = False) -> list[Any]:
    """Columns for latest (default), all, 2019 or 2015-2025. years maps a year to a column, in any order.

    With financial, years are named by the June they end in, so 2024/25 and 2024-25 mean 2025.
    """
    order = sorted(years)
    split = re.fullmatch(r"(\d{4})(?:/(?:\d\d)?|-)(\d\d)", str(wanted)) if financial else None
    if split:
        if (int(split[1]) + 1) % 100 != int(split[2]):
            raise SkillError(2, f"{wanted} is not one financial year; write 2024/25, or a range such as {order[0]}-{order[-1]}")
        wanted = str(int(split[1]) + 1)
    if wanted in (None, "latest"):
        return [years[order[-1]]]
    if wanted == "all":
        return [years[year] for year in order]
    found = re.fullmatch(r"(\d{4})(?:-(\d{4}))?", str(wanted))
    if not found:
        raise SkillError(2, f"{what} must be latest, all, a year such as {order[-1]}, or a range such as {order[0]}-{order[-1]}")
    low, high = int(found[1]), int(found[2] or found[1])
    if low > high:
        raise SkillError(2, f"{what} range {wanted} runs backwards")
    if low < order[0] or high > order[-1]:
        raise SkillError(2, f"no {what} {wanted}; this table covers {order[0]} to {order[-1]}")
    chosen = [years[year] for year in order if low <= year <= high]
    if not chosen:
        raise SkillError(2, f"no {what} {wanted}; this table has {', '.join(map(str, order))}")
    return chosen


# ---------------------------------------------------------------- answering


def today() -> date:
    return now().date()


def warn(meta: dict[str, Any], message: str) -> None:
    meta.setdefault("warnings", []).append(message)


def dated(meta: dict[str, Any], latest: date, max_age_days: int, what: str) -> None:
    """Record the data's own date, and say when a newer release was due."""
    meta["latest_data"] = latest.isoformat()
    age = (today() - latest).days
    if age > max_age_days:
        warn(meta, f"STALE: the newest {what} here is {latest.isoformat()}, {age} days ago. The publisher may have released newer figures that Figure.NZ does not have yet.")


def limited(rows: list[dict[str, Any]], limit: int, meta: dict[str, Any]) -> list[dict[str, Any]]:
    """Cut to --limit and say so, so a short list is never mistaken for the whole."""
    meta["rows_matched"], meta["rows_returned"] = len(rows), min(len(rows), limit)
    meta["truncated"] = len(rows) > limit
    if meta["truncated"]:
        warn(meta, f"PARTIAL: showing {limit} of {len(rows)} rows; raise --limit to see the rest.")
    named = [tuple(value for key, value in row.items() if key not in ("value", "note")) for row in rows]
    if len(set(named)) < len(named):
        warn(meta, "The source repeats a row here, so the same description appears more than once.")
    gaps = sum(1 for row in rows[:limit] if "value" in row and row["value"] is None)
    if gaps:
        warn(meta, f"{gaps} of the rows shown have no published value; see their note.")
    return rows[:limit]


def positive_int(value: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]{0,4}", value):
        raise argparse.ArgumentTypeError("must be a whole number from 1 to 99999")
    return int(value)


def show(key: str, value: object) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float)) and "year" not in key:
        return f"{value:,}"
    if isinstance(value, list):
        return "; ".join(str(item) for item in value)
    return str(value)


def print_human(meta: dict[str, Any], results: list[dict[str, Any]]) -> None:
    for row in results:
        print(" | ".join(f"{key.replace('_', ' ')}: {show(key, value)}" for key, value in row.items() if value is not None or key == "value"))
    if not results:
        print("No rows match.")
    print()
    for key, value in meta.items():
        if key != "warnings":
            print(f"{key.replace('_', ' ')}: {show(key, value)}")
    for warning in meta.get("warnings", []):
        print(f"! {warning}")


def run(argv: list[str] | None, build_parser: Callable[[], argparse.ArgumentParser], source_url: str, publisher: str, basis: str) -> int:
    """Parse, dispatch to args.func(args, meta) -> rows, and print one envelope."""
    argv = sys.argv[1:] if argv is None else argv
    meta: dict[str, Any] = provenance(source_url, publisher, licence=LICENCE)
    meta["basis"] = basis
    try:
        args = cli_args.parse(build_parser(), argv)
        results = args.func(args, meta)
    except SkillError as exc:
        if "--json" in argv:
            print(json.dumps(error_envelope(exc.code, str(exc), meta, retry_after=exc.retry_after), indent=2, ensure_ascii=False))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return exc.code
    if args.json:
        print(json.dumps(result_envelope(results, meta), indent=2, ensure_ascii=False))
    else:
        print_human(meta, results)
    return 0


def columns_by_year(table: Grid, end: Callable[[str], int] = lambda label: int(label[:4])) -> dict[int, int]:
    """Year -> column, leaving out years with no figure at all, such as a prepared but empty column."""
    filled = {column for _, values in table.rows for column, value in values.items() if isinstance(value, (int, float))}
    if not filled:
        raise SkillError(6, "source schema changed: the table has no figures")
    return {end(label): column for column, label in table.columns.items() if column in filled}


def sheet_rows(book: Workbook, name: str) -> Iterator[tuple[int, dict[int, object]]]:
    """Rows of the sheet with this name, ignoring case and spacing."""
    found = [sheet for sheet in book.sheets if fold(sheet) == fold(name)]
    if len(found) != 1:
        raise SkillError(6, f"source schema changed: worksheet {name!r} is missing")
    return book.rows(found[0])


# ---------------------------------------------------------------- places

PLACE_ENDING = re.compile(r" (?:district|city|region|territory|local board area|local board|unitary authority)$")
SPELLINGS = {
    "Wanganui": "Whanganui", "Manawatu-Wanganui": "Manawatu-Whanganui", "Aotea/Great Barrier": "Great Barrier",
    "Hawkes Bay": "Hawke's Bay",
}


def place_forms(label: str) -> set[str]:
    """Ways people write a published place name: without its ending, or an Auckland board without 'Auckland-'."""
    forms = {fold(label)}
    board = re.match(r"(?:total )?auckland\s*[-:]\s*(.+)", label, re.I)
    if board and label.lower().startswith("auckland"):
        forms |= {fold(board[1]), fold(f"{board[1]} local board"), fold(f"{board[1]} local board area")}
    forms |= {PLACE_ENDING.sub("", form) for form in forms}
    if any(form.endswith("local board area") for form in forms):
        forms |= {form.removesuffix(" area") for form in forms}
    for old, new in SPELLINGS.items():
        a, b = fold(old), fold(new)
        forms |= {re.sub(rf"\b{b}\b", a, form) for form in forms} | {re.sub(rf"\b{a}\b", b, form) for form in forms}
    return forms


def match_place(wanted: str, names: Iterable[str], what: str, aliases: dict[str, str] | None = None) -> str:
    if what == "region":
        wanted = re.sub(r"\s+region$", "", wanted.strip(), flags=re.I) or wanted
    return match_name(wanted, names, what, aliases=aliases, also=place_forms)
