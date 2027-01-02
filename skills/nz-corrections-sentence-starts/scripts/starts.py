"""Read Figure.NZ's Corrections tables: two whole CSV files and the small tables behind its charts."""
from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
from html.parser import HTMLParser


class Changed(ValueError):
    pass


class NoMatch(ValueError):
    pass


def fold(text: str) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", plain))


def results(page: str) -> list[dict]:
    """The list Figure.NZ embeds in search pages and in a table's list of charts."""
    at = page.find("results:", max(page.find("render_search_results"), 0))
    if at < 0:
        raise Changed("a Figure.NZ page no longer carries its list of results")
    try:
        return json.JSONDecoder().raw_decode(page[at + 8:].lstrip())[0]
    except json.JSONDecodeError:
        raise Changed("Figure.NZ's list of results could not be read") from None


# ---- the prison and remand files ------------------------------------------------------------

DIMENSIONS = {"offence": "Main offence", "age": "Age group", "sex": "Sex", "ethnicity": "Ethnic group", "length": "Duration"}
TOTALS = {"offence": "Total offences", "age": "total", "sex": "Total", "ethnicity": "Total", "length": "Total"}
SHOWN = {"60-*": "60 and over", "60+": "60 and over", "U": "Unknown", "0-19": "19 and under"}
KEEP_AS_IS = {"total", "Total", "Total offences"}


def shown(value: str) -> str:
    return "All" if value in KEEP_AS_IS else SHOWN.get(value, value)


def choose(query: str, values: list[str], what: str) -> str:
    """The one published value meant by a word or part of one."""
    wanted = fold(query)
    names = {value: fold(shown(value)) for value in values if value not in KEEP_AS_IS}
    found = [v for v, name in names.items() if wanted in {name, fold(v)}] or [v for v, name in names.items() if wanted and wanted in name]
    if len(found) == 1:
        return found[0]
    listed = "; ".join(shown(v) for v in (found or names))
    raise NoMatch(f"{what} {query!r} {'matches more than one: ' if found else 'is not in the source, which has: '}{listed}")


def cube(body: bytes) -> tuple[dict[tuple[str, ...], int], dict[str, list[str]], list[dict]]:
    """({(year, offence, age, sex, ethnicity, length): starts}, values of each dimension, unreadable rows)."""
    reader = csv.DictReader(io.TextIOWrapper(io.BytesIO(body), encoding="utf-8-sig", newline=""))
    needed = ["Year ended June", *DIMENSIONS.values(), "Value", "Value Unit"]
    missing = [c for c in needed if c not in (reader.fieldnames or [])]
    if missing:
        raise Changed(f"the Corrections file is missing columns: {', '.join(missing)}")
    data, values, skipped = {}, {name: {} for name in ("year", *DIMENSIONS)}, []
    for row in reader:
        key = (row["Year ended June"], *(row[column] for column in DIMENSIONS.values()))
        value = row["Value"] or ""
        if None in key or not re.fullmatch(r"20\d\d|1999", key[0]) or not value.isdigit() or row["Value Unit"] != "number":
            reason = row.get("Null Reason") or "not a number"
            skipped.append({**{n: shown(v or "") for n, v in zip(("year", *DIMENSIONS), key)}, "reason": reason, "_key": key})
            continue
        if key in data:
            raise Changed(f"the Corrections file repeats a row: {key}")
        data[key] = int(value)
        for name, part in zip(values, key):
            values[name][part] = None
    if not data:
        raise Changed("the Corrections file has no figures")
    for name, total in TOTALS.items():
        if total not in values[name]:
            raise Changed(f"the Corrections file has no total for {name}; it may be cut short")
    return data, {name: list(found) for name, found in values.items()}, skipped


# ---- the tables behind charts ---------------------------------------------------------------


class _Table(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.inside = self.done = False
        self.caption, self.rows, self.cell = "", [], None

    def handle_starttag(self, tag, attrs):
        if tag == "table" and not self.done and "data-table" in (dict(attrs).get("class") or "").split():
            self.inside = True
        elif self.inside and tag == "tr":
            self.rows.append([])
        elif self.inside and tag in ("td", "th", "caption"):
            self.cell = ""

    def handle_endtag(self, tag):
        if not self.inside:
            return
        if tag in ("td", "th") and self.cell is not None:
            self.rows[-1].append(" ".join(self.cell.split()))
            self.cell = None
        elif tag == "caption":
            self.caption, self.cell = " ".join((self.cell or "").split()), None
        elif tag == "table":
            self.inside, self.done = False, True

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data


def chart(page: str, measure: str) -> tuple[list[str], list[dict], list[dict]]:
    """(column names, rows, unreadable rows) of a chart's published table."""
    reader = _Table()
    reader.feed(page)
    if not reader.done or len(reader.rows) < 2:
        raise Changed("the Figure.NZ chart page no longer has its data table")
    if f"Measure: {measure}" not in reader.caption:
        raise Changed(f"the chart is about something else: {reader.caption[:200]}")
    head, *body = reader.rows
    if not head[-1].startswith("Number of "):
        raise Changed(f"the chart's figures are not a count: {head[-1]!r}")
    fixed = dict(re.findall(r"(?:^|, |\. )([A-Z][\w ]+): (.*?)(?=, [A-Z][\w ]+: |$)", reader.caption))
    rows, skipped = [], []
    for cells in body:
        value = cells[-1].replace(",", "") if len(cells) == len(head) else ""
        if not value.isdigit():
            skipped.append({"row": " | ".join(cells), "reason": "not a number"})
            continue
        rows.append({**{k: fixed[k] for k in ("Year ended June", "Sentence", "Order") if k in fixed}, **dict(zip(head[:-1], cells)), "starts": int(value)})
    return head[:-1], rows, skipped
