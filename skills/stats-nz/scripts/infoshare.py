#!/usr/bin/env python3
"""Infoshare tables: search, list choices, read cells.

Stats NZ plans to replace Infoshare in 2027. Everything that knows about its web
forms is in this module, so it can be removed or swapped without touching cli.py's
other commands. Infoshare has no API: this walks its public search and table forms
in one anonymous session carried in the address, with no cookies.
"""
from __future__ import annotations

import csv
import html
import io
import itertools
import re
import urllib.parse
from dataclasses import dataclass
from typing import Any, Callable

from polite import SourceError, fetch
from provenance import provenance, result_envelope
from releases import range_note

HOST = "infoshare.stats.govt.nz"
SEARCH_URL = "https://infoshare.stats.govt.nz/SearchPage.aspx"
CHANGE_NOTICE = "https://www.stats.govt.nz/tools/we-are-changing-our-data-tools"
LICENCE = "CC BY 4.0 (https://www.stats.govt.nz/about-us/copyright/). Attribute Stats NZ."
FIELD = "ctl00$MainContent$"
SEARCH_FIELD = FIELD + "ctlSearch$"
MAX_CELLS = 20_000
MAX_SEARCH_PAGES = 5
STATUS_FLAGS = {
    "P": "Provisional",
    "E": "Early estimate",
    "R": "Revised",
    "C": "Confidential",
    "S": "Suppressed",
}

SLAUGHTER_NZ = "Total New Zealand by kill by animal type (Monthly)"
STOCK_REGION = "Variable by Regional Council (Annual-Jun)"
FARM_COSTS = "Farm expense price index - Expense categories - (Base Dec 2013 = 1000) (Qrtly-Mar/Jun/Sep/Dec)"


@dataclass
class Page:
    text: str
    url: str
    content_type: str
    retrieved_at: str


@dataclass
class Variable:
    name: str
    field: str
    options: list[tuple[str, str]]  # (form value, label), in source order


@dataclass
class TableRef:
    title: str
    path: str
    last_updated: str
    target: str  # postback target that opens it

    def record(self) -> dict[str, str]:
        return {"table": self.title, "path": self.path, "last_updated": self.last_updated}


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()


def fold(text: str) -> str:
    return clean(text).casefold()


def request(url: str, form: list[tuple[str, str]] | None = None) -> Page:
    data = urllib.parse.urlencode(form).encode() if form is not None else None
    item = fetch(
        url,
        accept="text/html",
        browser_headers=False,
        data=data,
        headers={"Referer": url} if form is not None else None,
        allowed_hosts=frozenset({HOST}),
        expect_json=False,
    )
    page = Page(item.body.decode("utf-8-sig", "replace"), item.final_url, item.content_type, item.retrieved_at)
    reason = re.search(r"RedirectReason=(\w+)", page.url)
    if reason:
        raise SourceError(
            5, f"network error: Infoshare ended the session ({reason.group(1)}); it may be under maintenance", SEARCH_URL
        )
    return page


def hidden_fields(page: Page) -> list[tuple[str, str]]:
    fields = [
        (name, html.unescape(value))
        for name, value in re.findall(r'type="hidden" name="([^"]+)"[^>]*?value="([^"]*)"', page.text)
    ]
    if not any(name == "__VIEWSTATE" for name, _ in fields):
        raise SourceError(6, "Infoshare page has no form state; the site layout has changed", SEARCH_URL)
    return fields


def postback(page: Page, target: str) -> Page:
    fields = [(n, v) for n, v in hidden_fields(page) if n not in {"__EVENTTARGET", "__EVENTARGUMENT"}]
    return request(page.url, fields + [("__EVENTTARGET", target), ("__EVENTARGUMENT", "")])


def parse_search(text: str) -> tuple[int, list[TableRef], dict[int, str]]:
    """Return the stated total, this page's tables, and postback targets for other result pages."""
    if "Your search did not return any results" in text:
        return 0, [], {}
    total = re.search(r"Your search returned\s+([\d,]+)\s+results?", clean(text))
    if not total:
        raise SourceError(6, "Infoshare search page did not state a result count; the layout has changed", SEARCH_URL)
    tables = [
        TableRef(clean(title), html.unescape(path).strip().rstrip("\\"), clean(updated), html.unescape(target))
        for target, title, updated, path in re.findall(
            r"__doPostBack\('([^']*lbSelectTable)',''\)\">(.*?)</a>.*?"
            r"<i>Last updated: (.*?)</i>.*?<i>Table path: (.*?)</i>",
            text,
            re.S,
        )
    ]
    if not tables:
        raise SourceError(6, "Infoshare search results could not be read; the layout has changed", SEARCH_URL)
    pages = {
        int(number): html.unescape(target)
        for target, number in re.findall(r"__doPostBack\('([^']*)',''\)\"[^>]*>(\d+)</a>", text)
    }
    return int(total.group(1).replace(",", "")), tables, pages


def _search_form(page: Page, words: str, mode: str, discontinued: bool) -> Page:
    fields = hidden_fields(page) + [
        (SEARCH_FIELD + "tbSearchText", words),
        (SEARCH_FIELD + "rblSearchOptions", mode),
        (SEARCH_FIELD + "btnSearch.x", "5"),
        (SEARCH_FIELD + "btnSearch.y", "5"),
    ]
    if discontinued:
        fields.append((SEARCH_FIELD + "cbIncludeDiscontinued", "on"))
    return request(page.url, fields)


def search(
    words: str, *, limit: int = 20, discontinued: bool = False, exact: bool = False, max_pages: int = MAX_SEARCH_PAGES,
    wanted: Callable[[TableRef], bool] | None = None,
) -> tuple[int, list[TableRef], Page]:
    """Search table names, groups and choices. Reads result pages until *limit*, a *wanted* table or the page bound."""
    words = " ".join(words.split())
    if not words:
        raise SourceError(2, "search words cannot be empty", SEARCH_URL)
    if len(words) > 80:
        raise SourceError(2, "Infoshare accepts at most 80 characters of search words", SEARCH_URL)
    mode = "rbSearchOptionsExact" if exact else "rbSearchOptionsAnd"
    page = _search_form(request(SEARCH_URL), words, mode, discontinued)
    total, tables, pages = parse_search(page.text)
    number, last = 1, tables
    while len(tables) < min(limit, total) and number < max_pages and number + 1 in pages and not (wanted and any(map(wanted, last))):
        number += 1
        page = postback(page, pages[number])
        _, last, pages = parse_search(page.text)
        # Targets belong to the page they came from; only the last page can be opened from.
        tables = tables + last
    return total, tables[:limit], page


def parse_variables(text: str) -> tuple[str, str, list[Variable]]:
    """Return group, table title and the choices on a Select variables page."""
    group = re.search(r"<h3>Group:(.*?)</h3>", text, re.S)
    title = re.search(r"<h2>Table:(.*?)</h2>", text, re.S)
    variables = []
    for name, field, options in re.findall(
        r"<h6>(.*?)</h6>.*?<select[^>]*name=\"([^\"]+lbVariableOptions)\"[^>]*>(.*?)</select>", text, re.S
    ):
        variables.append(
            Variable(
                clean(name),
                html.unescape(field),
                [(html.unescape(v), clean(label)) for v, label in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)', options)],
            )
        )
    if not group or not title or len(variables) < 2 or variables[-1].name != "Time" or not all(v.options for v in variables):
        raise SourceError(6, "Infoshare table choices could not be read; the layout has changed", SEARCH_URL)
    return clean(group.group(1)), clean(title.group(1)), variables


def open_table(title: str, path: str | None = None, discontinued: bool = False, *, current_only: bool = False) -> tuple[TableRef, Page, list[Variable]]:
    """Open one table by its exact title, or its path when several share a title."""
    # Some titles hold double spaces that an exact phrase must repeat, so search on the part
    # before the bracketed base and frequency, then require the whole title to match.
    # A search for words with "&" in them finds nothing, so use the longest part without it.
    phrase = max(clean(title).split(" (")[0].split("&"), key=len).strip(" -,")
    if len(phrase) > 80:
        phrase = phrase[:81].rsplit(" ", 1)[0]

    def wanted(table: TableRef) -> bool:
        return fold(table.title) == fold(title) and (not path or fold(path) in fold(table.path))

    # Reading stops at the page that has the table: it can only be opened from there.
    total, tables, page = search(phrase, limit=1000, exact=True, discontinued=discontinued, wanted=wanted)
    matches = [table for table in tables if wanted(table)]
    if not matches and not discontinued and not current_only:  # `search --discontinued` lists more tables, and each must open too
        return open_table(title, path, True)
    if not matches and total > len(tables):
        raise SourceError(
            2, f"{total} Infoshare tables match {phrase!r} and none of the first {len(tables)} is that table; check its full name", SEARCH_URL
        )
    if not matches:
        close = "; ".join(t.title for t in tables[:5])
        raise SourceError(
            2,
            f"no Infoshare table is called {title!r}" + (f" under {path!r}" if path else "")
            + (f". Close: {close}" if close else ". Use infoshare search to find the exact name"),
            SEARCH_URL,
        )
    if len(matches) > 1:
        raise SourceError(
            2, "several Infoshare tables share that name; add --path with one of: " + "; ".join(t.path for t in matches), SEARCH_URL
        )
    opened = postback(page, matches[0].target)
    _, opened_title, variables = parse_variables(opened.text)
    if fold(opened_title) != fold(title):
        raise SourceError(6, f"Infoshare opened a different table: {opened_title}", SEARCH_URL)
    return matches[0], opened, variables


def parse_selects(raw: list[str]) -> dict[str, list[str]]:
    chosen: dict[str, list[str]] = {}
    for item in raw:
        name, sep, values = item.partition("=")
        labels = [v.strip() for v in values.split(";") if v.strip()]
        if not sep or not name.strip() or not labels:
            raise SourceError(2, "--select must look like 'Variable=Choice;Another choice'", SEARCH_URL)
        chosen.setdefault(fold(name), []).extend(labels)
    return chosen


def choose(variables: list[Variable], chosen: dict[str, list[str]]) -> list[list[tuple[str, str]]]:
    """Match wanted labels to choices: exact, else the only one containing the words. Never guess."""
    names = {fold(v.name): v for v in variables[:-1]}
    unknown = [name for name in chosen if name not in names]
    if unknown:
        raise SourceError(
            2, f"table has no variable {', '.join(unknown)}; it has: {', '.join(v.name for v in variables[:-1])}", SEARCH_URL
        )
    picks = []
    for variable in variables[:-1]:
        wanted = chosen.get(fold(variable.name))
        if not wanted:
            if len(variable.options) > 1:
                sample = "; ".join(label for _, label in variable.options[:8])
                raise SourceError(
                    2, f"choose at least one {variable.name!r} with --select. Choices ({len(variable.options)}): {sample}", SEARCH_URL
                )
            picks.append(list(variable.options))
            continue
        if len(wanted) == 1 and fold(wanted[0]) == "all":
            picks.append(list(variable.options))
            continue
        labels: set[str] = set()
        for want in wanted:
            near = [label for _, label in variable.options if fold(label) == fold(want)]
            near = near or [label for _, label in variable.options if fold(want) in fold(label)]
            if not near:
                raise SourceError(2, f"{variable.name!r} has no choice called {want!r}; run infoshare options to list them", SEARCH_URL)
            if len(near) > 1:
                raise SourceError(2, f"{want!r} matches several {variable.name!r} choices: {'; '.join(near[:12])}", SEARCH_URL)
            labels.add(near[0])
        found = [option for option in variable.options if option[1] in labels]
        picks.append(found)
    return picks


def period_key(label: str) -> tuple[int, int]:
    """Order 2026, 2026M10 and 2026Q3 by the last month they cover (annual sorts first in its year)."""
    match = re.fullmatch(r"(\d{4})(?:([MQ])(\d{1,2}))?", label)
    if not match:
        raise SourceError(6, f"Infoshare period {label!r} is in an unknown format", SEARCH_URL)
    number = int(match.group(3) or 0)
    return int(match.group(1)), number * 3 if match.group(2) == "Q" else number


def bound_key(raw: str, *, end: bool) -> tuple[int, int]:
    match = re.fullmatch(r"(\d{4})(?:[-.](\d{1,2}))?", raw.strip())
    if not match or (match.group(2) and not 1 <= int(match.group(2)) <= 12):
        raise SourceError(2, f"date must be YYYY or YYYY-MM, got {raw!r}", SEARCH_URL)
    return int(match.group(1)), int(match.group(2)) if match.group(2) else (12 if end else 0)


def in_range(label: str, start: str | None, end: str | None) -> bool:
    low = bound_key(start, end=False) if start else (0, 0)
    high = bound_key(end, end=True) if end else (9999, 12)
    key = period_key(label)
    # An annual period has no month, so compare it on the year alone.
    return low <= key <= high if key[1] else low[0] <= key[0] <= high[0]


def choose_periods(time: Variable, start: str | None, end: str | None, last: int | None) -> list[tuple[str, str]]:
    ordered = sorted(time.options, key=lambda option: period_key(option[1]))
    kept = [option for option in ordered if in_range(option[1], start, end)]
    if not kept:
        raise SourceError(2, f"table has no periods in that range; it covers {ordered[0][1]} to {ordered[-1][1]}", SEARCH_URL)
    return kept[-last:] if last else kept


def absent_periods(labels: list[str]) -> list[str]:
    """Periods missing between the first and last label."""
    first, last = min(labels, key=period_key), max(labels, key=period_key)
    kind = first[4:5]
    count = {"M": 12, "Q": 4}.get(kind, 1)
    have, digits = {period_key(label) for label in labels}, max(map(len, labels)) - 5
    every = [f"{year}{kind}{part:0{digits}d}" if kind else str(year) for year in range(int(first[:4]), int(last[:4]) + 1) for part in range(1, count + 1)]
    return [label for label in every if period_key(first) < period_key(label) < period_key(last) and period_key(label) not in have]


def parse_table_csv(text: str, picks: list[list[str]], names: list[str], periods: list[str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Parse the CSV with status flags. The headings must be exactly the choices asked for."""
    def broken(why: str) -> SourceError:
        return SourceError(6, f"Infoshare table could not be read: {why}", SEARCH_URL)

    try:
        lines = list(csv.reader(io.StringIO(text), strict=True))
    except csv.Error as exc:
        raise broken(str(exc)) from exc
    stop = next((i for i, line in enumerate(lines) if line and line[0].strip() == "Table information:"), None)
    depth = len(picks)
    if stop is None or stop < depth + 2:
        raise broken("the download is incomplete or its layout has changed")
    expected = list(itertools.product(*picks))
    # Infoshare flags only figures that are not final. If any is flagged, every value is followed
    # by a flag column; if none is, there are no flag columns at all.
    widths = {len(line) for line in lines[1:stop]}
    step = next((step for step in (1, 2) if widths == {1 + step * len(expected)}), None)
    if step is None:
        raise broken(f"asked for {len(expected)} columns but the rows have {sorted(widths)} cells")
    headings = []
    for line in lines[1 : 1 + depth]:
        filled, current = [], ""
        for cell in line[1:]:
            current = clean(cell) or current
            filled.append(current)
        headings.append(filled[::step])
    if [tuple(map(fold, combo)) for combo in zip(*headings)] != [tuple(map(fold, combo)) for combo in expected]:
        raise broken("the column headings do not match the choices requested")

    rows = []
    seen = []
    for line in lines[1 + depth : stop]:
        period = line[0].strip()
        seen.append(period)
        for index, combo in enumerate(expected):
            raw = line[1 + step * index].strip()
            flag = line[2 + step * index].strip() if step == 2 else ""
            value: float | int | None = None
            if raw != "..":
                if raw in STATUS_FLAGS and not flag:
                    flag = raw
                else:
                    try:
                        value = float(raw.replace(",", ""))
                    except ValueError as exc:
                        raise broken(f"unexpected value {raw!r} in {period}") from exc
                    value = int(value) if value.is_integer() else value
            if flag and flag not in STATUS_FLAGS:
                raise broken(f"unknown status flag {flag!r} in {period}")
            rows.append(
                {
                    "period": period,
                    **dict(zip(names, combo)),
                    "value": value,
                    "available": value is not None,
                    "status": STATUS_FLAGS.get(flag, "Final" if value is not None else "Not available"),
                    "provisional": None if value is None else flag in {"P", "E"},
                }
            )
    if sorted(seen) != sorted(periods):
        missing = sorted(set(periods) - set(seen))
        raise broken("periods missing from the download: " + (", ".join(missing[:6]) or "duplicate rows"))

    footer = [line[0].strip() if line else "" for line in lines[stop + 1 :]]

    def block(start: str, *ends: str) -> list[str]:
        if start not in footer:
            return []
        out = []
        for entry in footer[footer.index(start) + 1 :]:
            if entry in ends:
                break
            if entry:
                out.append(entry)
        return out

    units = block("Units:", "Footnotes:", "Symbols:")
    updated = [
        match.group(0)
        for entry in block("Last updated:", "Source: Statistics New Zealand")
        if (match := re.search(r"\d{2} [A-Z][a-z]+ \d{4}(?: \d{1,2}:\d{2}[ap]m)?", entry))
    ]
    if not units or not updated:
        raise broken("units or last-updated date are missing")
    return rows, {
        "units": "; ".join(re.sub(r", Magnitude = Units$", "", unit) for unit in units),
        "last_updated": "; ".join(dict.fromkeys(updated)),
        "footnotes": block("Footnotes:", "Symbols:"),
        "table_reference": " ".join(block("Table reference:", "Last updated:")),
    }


def seasonal_note(*texts: str) -> str:
    text = " ".join(texts).lower()
    if "seasonally adjusted" in text:
        return "Seasonally adjusted"
    if "trend" in text:
        return "Trend"
    return "Not stated by the table; treat as not seasonally adjusted"


def get_table(
    title: str,
    selects: dict[str, list[str]],
    *,
    path: str | None = None,
    start: str | None = None,
    end: str | None = None,
    last: int | None = None,
    usual: int | None = None,
    current_only: bool = False,
) -> dict[str, Any]:
    """Read one table. `usual` is how many periods to show when the caller gives neither dates nor `last`."""
    asked = last
    last = last or (None if start or end else usual)
    ref, page, variables = open_table(title, path, current_only=current_only)
    picks = choose(variables, selects)
    periods = choose_periods(variables[-1], start, end, last)
    cells = len(periods)
    for pick in picks:
        cells *= len(pick)
    if cells > MAX_CELLS:
        raise SourceError(2, f"that asks for {cells:,} cells; the limit is {MAX_CELLS:,}. Choose fewer values or periods", SEARCH_URL)

    fields = hidden_fields(page)
    for variable, pick in zip(variables, [*picks, periods]):
        fields += [(variable.field, value) for value, _ in pick]
        fields.append((variable.field.replace("lbVariableOptions", "tbSelected"), str(len(pick))))
    # The plain CSV leaves out status flags, so go through the options page to turn them on.
    options = request(page.url, fields + [(FIELD + "dlOutputOptions", "csv"), (FIELD + "btnOptions.x", "5"), (FIELD + "btnOptions.y", "5")])
    if FIELD + "cbShowStatusFlags" not in options.text:
        raise SourceError(6, "Infoshare options page has no status flag setting; the layout has changed", SEARCH_URL)
    decimals = re.search(r'name="ctl00\$MainContent\$tbDecimalPlaces"[^>]*value="(\d)"', options.text)
    selector = FIELD + "TimeVariableSelector$"
    form = hidden_fields(options) + [(selector + "lbVariableOptions", value) for value, _ in periods]
    form += [
        (selector + "tbSelected", str(len(periods))),
        (FIELD + "cbShowZeroRows", "on"),
        (FIELD + "cbShowStatusFlags", "on"),
        (FIELD + "tbDecimalPlaces", decimals.group(1) if decimals else "2"),
        (FIELD + "dlOutputOptions", "csv"),
        (FIELD + "btnGo.x", "5"),
        (FIELD + "btnGo.y", "5"),
    ]
    download = request(options.url, form)
    if "csv" not in download.content_type:
        raise SourceError(6, "Infoshare did not return the table as CSV", SEARCH_URL)
    labels = [[label for _, label in pick] for pick in picks]
    names = [variable.name for variable in variables[:-1]]
    rows, info = parse_table_csv(download.text, labels, names, [label for _, label in periods])
    for row in rows:
        row["units"] = info["units"]
    newest = max((label for _, label in variables[-1].options), key=period_key)
    # Look for gaps along everything the table offers, so one at the edge of the range asked for is seen too.
    offered = [label for _, label in variables[-1].options]
    absent = [label for label in absent_periods(offered) if in_range(label, start, end)]
    cut = bool(last) and len(periods) < sum(in_range(label, start, end) for label in offered)
    if cut:
        absent = [label for label in absent if period_key(label) > period_key(periods[0][1])]
    oldest = min(offered, key=period_key)
    kind = newest[4:5]

    def month(key: tuple[int, int]) -> int:
        return key[0] * 12 + (max(key[1], 1) if kind else 0)  # a year on its own starts in January

    # When --last shortens the answer, the caller chose how far back to go, so only the end can fall short.
    note = range_note(month(period_key(oldest)), month(period_key(newest)), {"M": 1, "Q": 3}.get(kind, 12),
                      month(bound_key(start, end=False)) if start and not cut else None, month(bound_key(end, end=True)) if end else None,
                      f"{oldest} to {newest}")
    if cut and start:
        note = " ".join(filter(None, (f"--last kept only the newest {len(periods)} of the periods from {start}; leave it out for the rest.", note)))
    if asked and asked > len(periods):
        between = "".join((f" from {start}" if start else "", f" to {end}" if end else ""))
        short = f"The table has only {len(periods)} of the {asked} periods asked for{between}; it covers {oldest} to {newest}."
        note = " ".join(filter(None, (short, note)))
    # A period can be there with no figure in it: suppressed, confidential or not collected.
    blank = [", ".join(str(row[k]) for k in ("period", *names)) for row in rows if not row["available"]]
    meta: dict[str, Any] = provenance(
        SEARCH_URL, "Stats NZ", licence=LICENCE, latest_data=newest, retrieved_at=download.retrieved_at
    )
    meta.update(
        {
            "table": ref.title,
            "path": ref.path,
            "table_reference": info["table_reference"],
            "last_updated": info["last_updated"],
            "units": info["units"],
            "seasonal_adjustment": seasonal_note(ref.title, *(label for pick in labels for label in pick)),
            "footnotes": info["footnotes"],
            "periods_returned": len(periods),
            "complete": not absent and not note and not blank,
            **({"range_note": note} if note else {}),
            "missing_periods": absent,
            "unavailable_value_count": len(blank),
            "unavailable_values": blank[:MAX_LISTED],
            "note": "Totals and their parts are separate rows. Do not add them together.",
        }
    )
    return result_envelope(rows, meta)


MAX_LISTED = 50
FARM_TYPES = [
    "All farms", "Dairy farms", "Sheep and beef farms", "Sheep, beef, and grain farms", "Horticulture and fruit growing farms",
    "Poultry, deer, and other livestock", "Cropping and other farms",
]


def farm_table(
    topic: str,
    *,
    items: list[str] | None = None,
    regions: list[str] | None = None,
    farm_types: list[str] | None = None,
    start: str | None = None,
    end: str | None = None,
    last: int | None = None,
) -> dict[str, Any]:
    """Read one of three farm tables with its usual choices filled in."""
    if topic == "slaughter":
        title, path, periods = SLAUGHTER_NZ, "Livestock Slaughtering", 13
        chosen = {
            "Unit": ["Number"], "Kill Type": ["Total Kill"],
            "Observations": items or ["Cows - Dairy", "Total All Cattle", "Lambs", "Total All Sheep"],
        }
    elif topic == "stock":
        title, path, periods = STOCK_REGION, "Agriculture", 3
        chosen = {
            "Regions": regions or ["Total New Zealand"],
            "Observations": items or ["Total Dairy Cattle (including Bobby Calves)", "Total Beef Cattle", "Total Sheep"],
        }
    else:
        title, path, periods = FARM_COSTS, "Farm Inputs", 5
        chosen = {
            "Expense": [
                f"{farm} - {item}"
                for farm in farm_types or ["All farms"]
                for item in items or ["All inputs excluding livestock", "ALL INPUTS INCLUDING LIVESTOCK"]
            ]
        }
    selects = {fold(name): labels for name, labels in chosen.items()}
    return get_table(title, selects, path=path, start=start, end=end, last=last, usual=periods, current_only=True)
