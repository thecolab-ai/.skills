#!/usr/bin/env python3
"""Read Melbourne's myki tables and the separate Transport Victoria fare change notice."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "transport.vic.gov.au"
URL = "https://transport.vic.gov.au/tickets-and-payments/fares/metropolitan-train-tram-and-bus-fares"
NEWS = "https://transport.vic.gov.au/news-and-resources/news/annual-fare-change"
OWNER = "© Copyright State of Victoria (Department of Transport and Planning)"
LICENCE = "CC BY 4.0, exclusions apply. https://transport.vic.gov.au/website-terms/copyright"
ZONE = "Australia/Melbourne"
MONEY = "myki Money fares"
PASS = "myki Pass fares"
ZONES = ["Zone 1 + 2", "Zone 2"]
HEADINGS = [["Fare type", "Free Tram Zone", *ZONES, "Weekend / daily cap", "Public holiday daily cap"],
            ["Weekly rate 7-day pass", *ZONES], ["Daily rate for 28-365*day myki Pass", *ZONES]]
LABELS = ["Full fare, two hours", "Full fare, daily",
          "Concession (incl. Senior, DSP and Carer), two hours", "Concession daily"]


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(fragment):
    fragment = re.sub(r"</li>\s*<li\b[^>]*>", " | ", fragment, flags=re.I)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).replace("\u200b", "").split())


def page_data(page, title):
    if "</html>" not in page or re.search(r"""\brel\s*=\s*['"]?next\b|pager__item""", page, re.I):
        raise ValueError("Incomplete page")
    raw, = re.findall(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
    route = json.loads(raw)["props"]["pageProps"]["page"]["layout"]["sitecore"]["route"]
    stamp = route["updated"]
    if route["fields"]["Title"]["value"] != title or not stamp.endswith("Z"):
        raise ValueError("Unknown page or date")
    datetime.fromisoformat(stamp.rstrip("Z"))
    return route


def sections(node):
    if isinstance(node, dict):
        fields = node.get("fields")
        if isinstance(fields, dict) and isinstance(fields.get("Title"), dict):
            title = fields["Title"].get("value")
            if title in (MONEY, PASS):
                yield title, fields["Content"]["value"]
        for value in node.values():
            yield from sections(value)
    elif isinstance(node, list):
        for value in node:
            yield from sections(value)


def parse_table(table, index, warnings):
    head, *body = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    names = [clean(x) for x in re.findall(r"<th>(.*?)</th>", head, re.S)]
    labels = LABELS if index == 0 else ["Full fare", "Concession"]
    if (names != HEADINGS[index] or len(body) != len(labels)
            or table.count("<tr") != len(body) + 1 or head.count("<th") != len(names)):
        raise ValueError("Fare table layout changed")
    rows = []
    for pos, (label, row) in enumerate(zip(labels, body)):
        if index == 0 and pos == 0:
            span = '<td rowspan="4">Free</td>'
            if row.count(span) != 1 or row.split(span)[0].count("<td") != 1:
                raise ValueError("Free Tram Zone span changed")
            row = row.replace('<td rowspan="4">', '<td>')
        cells = [clean(x) for x in re.findall(r"<td>(.*?)</td>", row, re.S)]
        if len(cells) != row.count("<td"):
            raise ValueError("Unexpected fare span")
        if index == 0 and pos:
            cells.insert(1, "Free")
        where = f"{names[0]} row {pos + 1} ({label})"
        if len(cells) != len(names) or cells[0] != label:
            warnings.append(f"Skipped {where} with unexpected label or cell count")
            continue
        rates = dict(zip(names[1:], cells[1:]))
        invalid = []
        for column, value in rates.items():
            if column == "Free Tram Zone":
                continue
            if column.endswith("cap") and label.endswith("two hours"):
                if value != "N/A":
                    invalid.append(column)
            elif not re.fullmatch(r"\$[0-9]+\.[0-9]{2}", value):
                invalid.append(column)
        if invalid:
            warnings.append(f"Skipped {where} with invalid {', '.join(invalid)}")
            continue
        rows.append(dict(product="money" if not index else "pass", basis=names[0], fare_type=label,
                         group="full" if label.startswith("Full") else "concession", rates=rates))
    return rows


def fares(page, warnings=None):
    if warnings is None:
        warnings = []
    route = page_data(page, "Metropolitan train, tram and bus fares")
    parts = list(sections(route["placeholders"]))
    if len(parts) != 2:
        raise ValueError("Missing or repeated myki section")
    items = dict(parts)
    rows, notes = [], {}
    for key, indices in ((MONEY, [0]), (PASS, [1, 2])):
        fragment = items[key]
        tables = re.findall(r"<table\b[^>]*>(.*?)</table>", fragment, re.S)
        if len(tables) != len(indices) or fragment.count("<table") != len(indices):
            raise ValueError("Unexpected table count")
        for table, index in zip(tables, indices):
            parsed = parse_table(table, index, warnings)
            if not parsed:
                raise ValueError("No verifiable fares in table")
            rows.extend(parsed)
        notes[key] = clean(re.sub(r"<table\b.*?</table>", "", fragment, flags=re.S))
    if "weekday public holidays" not in notes[MONEY] or "325 days" not in notes[PASS]:
        raise ValueError("Missing fare conditions")
    return rows, notes, route["updated"]


def announcement(page, rows, today):
    title = "Annual fare change and end of half-price fares"
    route = page_data(page, title)
    main, = re.findall(r"<main>(.*?)</main>", page, re.S)
    content = clean(re.sub(r"<(script|style)\b.*?</\1>", "", main, flags=re.S))
    date, = re.findall(r"From (\d{1,2} [A-Z][a-z]+ 20\d\d),", content)
    effective = datetime.strptime(date, "%d %B %Y").date()
    amounts = re.findall(r"\$[0-9]+\.[0-9]{2}", content)
    if (len(amounts) != 4 or title not in content or "weekends and public holidays" not in content
            or "Youth myki" not in content or "No ticket is required for regional bus travel." not in content):
        raise ValueError("Incomplete fare change notice")
    # Verify the labels before attaching amounts to a category.
    amount = r"(\$[0-9]+\.[0-9]{2})"
    pairs = re.findall(amount + r" per day( on weekends and public holidays)? for full fare and "
                       + amount + r" for concession(?= (?:\| )?\$|\.(?: |$))", content)
    if len(pairs) != 2 or pairs[0][1] or not pairs[1][1] or f"From {date}, the weekday daily cap" not in content:
        raise ValueError("Cannot identify announced caps")
    caps = {day: {"full": pair[0], "concession": pair[2]}
            for day, pair in zip(("weekday", "weekend_and_public_holiday"), pairs)}
    daily = {r["group"]: r["rates"] for r in rows if r["product"] == "money"
             and r["fare_type"].endswith("daily")}
    match = None
    if len(daily) == 2:
        match = all(rates[ZONES[0]] == caps["weekday"][group] and
                    rates["Weekend / daily cap"] == rates["Public holiday daily cap"]
                    == caps["weekend_and_public_holiday"][group] for group, rates in daily.items())
    return dict(source_url=NEWS, updated=route["updated"], text=content, change_from=date, daily_caps=caps,
                change_date_reached=today >= effective, zone_1_2_and_caps_match_notice=match)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=1500000,
                                         expect_json=False)
    if not isinstance(final, str) or final.split("#", 1)[0].removesuffix("/") != url:
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("product", type=lambda s: plain(s).removeprefix("myki "), choices=("money", "pass"))
    parser.add_argument("--group", type=lambda s: plain(s).removesuffix(" fare"), choices=("full", "concession"))
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        warnings = []
        rows, notes, stamp = fares(fetch_text(URL), warnings)
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        matches = [r for r in rows if r["product"] == args.product and (not args.group or r["group"] == args.group)]
        if not matches:
            raise ValueError("Missing fare rows")
        url = NEWS
        change = announcement(fetch_text(NEWS), rows, datetime.now(ZoneInfo(ZONE)).date())
        change["retrieved_at"] = provenance(NEWS, OWNER)["retrieved_at"]
        warning = "Table effective dates unknown. Applicability to any trip or date is unconfirmed. Keep the dated notice with the rates."
        if change["zone_1_2_and_caps_match_notice"] is None:
            warning += " Daily table comparison unavailable due to skipped rows."
        elif not change["zone_1_2_and_caps_match_notice"]:
            warning += " Table and announced daily amounts differ."
        if warnings:
            meta.update(partial=True, skipped=len(warnings), warnings=warnings)
        meta.update(total=len(rows) + len(warnings), returned=len(matches), paging_complete=True, currency="AUD",
                    conditions=notes[MONEY if args.product == "money" else PASS], notice=change,
                    warning=warning, time_zone=ZONE)
        return result_envelope(matches, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        return error_envelope(6, "Cannot verify myki tables or fare change notice", provenance(url, OWNER))


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        n = m["notice"]
        print(OWNER, LICENCE, URL, sep=" | ")
        print(f"AUD | {ZONE} | table page updated {m['latest_data']} | retrieved {m['retrieved_at']}")
        print(m["warning"])
        if m.get("partial"):
            print(f"Skipped fare rows {m['skipped']}", *m["warnings"], sep="\n")
        print(NEWS, "updated", n["updated"], "retrieved", n["retrieved_at"])
        print(n["text"])
        print(m["conditions"])
        print(f"{m['returned']} of {m['total']} table rows")
        for row in data["results"]:
            print(row["basis"], row["fare_type"], *(f"{k} {v}" for k, v in row["rates"].items()), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
