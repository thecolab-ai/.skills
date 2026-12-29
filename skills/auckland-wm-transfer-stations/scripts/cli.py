#!/usr/bin/env python3
"""Read one WM New Zealand Auckland transfer station schedule."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.wm.nz"
INDEX = "https://www.wm.nz/my-region/auckland/"
OWNER = "Waste Management NZ Limited"
STATIONS = {
    "north-shore": ("north-shore", "North Shore Refuse & Recycling Transfer Station"),
    "papakura": ("papakura-recycle-and", "Papakura Recycle and Transfer Station"),
    "east-tamaki": ("east-tamaki", "East Tamaki Transfer Station"),
}
WARNING = ("No schedule revision date. Prices and hours may be stale. Holiday notices may lack a year "
           "or differ from the regular table. Check the station before travelling. Blank prices are unknown.")
UNSAFE = re.compile(r'<(?:s|strike|del)\b|\bhidden\b|display\s*:\s*none|line-through|\ufffd', re.I)
PRICE = re.compile(r"\$(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{2})?(?: per tonne)?")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def station_key(value):
    term = plain(value).replace(" & ", " and ")
    if term == "east tamaki refuse transfer station":
        return "east-tamaki"
    for key, (_, title) in STATIONS.items():
        if term in (plain(key), plain(title).replace(" & ", " and "), plain(key) + " transfer station"):
            return key
    return value


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok):
    if not ok:
        raise ValueError("Incomplete or changed station schedule")


def text(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def lines(raw):
    require(not UNSAFE.search(raw))
    return [v for part in re.split(r"</(?:li|p|h[1-6]|div|td)>|<br\s*/?>", raw) if (v := text(part))]


def table_rows(raw):
    rows = re.findall(r"<tr\b.*?</tr>", raw, re.S)
    frame = re.sub(r"<tr\b.*?</tr>", "", raw, flags=re.S)
    require(rows and len(rows) == raw.count("<tr") == raw.count("</tr>"))
    require(not text(frame) and not UNSAFE.search(frame))
    return rows


def cells(row):
    values = [text(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
    require(values and len(values) == row.count("<td") == row.count("</td>"))
    require(" ".join(filter(None, values)) == text(row) and not UNSAFE.search(row))
    return values


def prices(table, skipped):
    head, *rows = table_rows(table)
    labels = cells(head)
    require(labels[0] == "Description" and [v.rstrip("*") for v in labels[1:]]
            in (["Refuse", "Green"], ["Refuse", "Green", "Cleanfill"]))
    require("span=" not in head)
    split, = [i for i, row in enumerate(rows) if text(row) == "Extras"]
    require(split and split < len(rows) - 1 and not UNSAFE.search(rows[split]))
    result = []
    carry = None
    for pos, row in enumerate(rows):
        if pos == split:
            continue
        label = text(row.partition("</td>")[0])[:90] or f"row {pos + 1}"
        group, carry = carry, None
        if group:
            label = group + " / Tonnage rate"
        try:
            values = cells(row)
            require(values[0])
            if pos < split:
                require("span=" not in row and len(values) == len(labels))
                label = values[0]
                require(all(PRICE.fullmatch(v) for v in values[1:3]))
                require(all(not v or PRICE.fullmatch(v) for v in values[3:]))
                result.append(dict(section="load", item=label,
                                   prices={k: v or None for k, v in zip(labels[1:], values[1:])}))
            else:
                nonempty = [v for v in values if v]
                if group and (values[0] != "Tonnage rate" or "span=" in row):
                    # A standalone extra spans both price columns. Never inherit
                    # the preceding label when its second row has disappeared.
                    require(values[0] != "Tonnage rate" and len(values) == 2
                            and re.search(r'</td>\s*<td\b[^>]*colspan="2"', row))
                    skipped.append("Price: " + label)
                    group = None
                if "rowspan" in row:
                    require(not group and re.match(r'<tr\b[^>]*>\s*<td\b[^>]*rowspan="2"', row)
                            and row.count("rowspan") == 1 and "colspan" not in row
                            and len(values) == 3 and values[:2] == ["Polystyrene", "Minimum charge"])
                    carry = nonempty[0]
                else:
                    require(len(nonempty) == 2)
                label = " / ".join(([group] if group else []) + nonempty[:-1])
                require(not ("tonnage rate" in label.lower() and not group))
                require(PRICE.fullmatch(nonempty[-1]) and "$" not in label)
                result.append(dict(section="extra", item=label, prices={"Extra": nonempty[-1]}))
        except ValueError:
            skipped.append("Price: " + label)
    if carry:
        skipped.append("Price: " + carry + " / Tonnage rate")
    require(result)
    return result


def parse(page, station):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require("</html>" in page and not re.search(r"""rel\s*=\s*['"]?next\b|[?&]page=|/page/\d+""", page, re.I))
    title, = re.findall(r"<title>(.*?)</title>", page, re.S)
    require(text(title) == STATIONS[station][1])
    tables = re.findall(r"<table\b.*?</table>", page, re.S)
    require(len(tables) == page.count("<table") == page.count("</table>") in (3, 4))
    rates, details, hours, *extra = tables
    block, = re.findall(r"<h2>Prices</h2>(.*?)</div>", page, re.S)
    require(rates in block)
    skipped = []
    header, *info = table_rows(details)
    label, = cells(header)
    require(label.casefold() in ("site details", "transfer station details"))
    site_details = []
    for pos, row in enumerate(info, 1):
        try:
            detail, = cells(row)
            require(detail)
            site_details.append(detail)
        except ValueError:
            skipped.append("Site details: " + (text(row)[:90] or f"row {pos}"))
    conditions = lines(block.replace(rates, ""))
    if extra:
        require("Important General Conditions" in text(extra[0]))
        conditions.extend(lines(extra[0]))
    notes = " ".join(conditions).lower()
    require(all(word in notes for word in ("gst", "cash", "hazardous", "green" if station == "east-tamaki" else "exclusions")))
    notices = []
    pattern = r'<h3>([^<]+)</h3>\s*<div class="wm-coloured-text-inner">'
    panels = list(re.finditer(pattern, page))
    require(len(panels) == page.count('class="wm-coloured-text-inner"'))
    for match in panels:
        heading = match[1]
        depth = 1
        for tag in re.finditer(r"</?div\b[^>]*>", page[match.end():]):
            depth += -1 if tag[0].startswith("</") else 1
            if not depth:
                break
        require(depth == 0)
        try:
            body = lines(page[match.end():match.end() + tag.start()])
            require(body)
            notices.append(dict(heading=text(heading), lines=body))
        except ValueError:
            skipped.append("Notice: " + text(heading))
    fees = prices(rates, skipped)
    head, *days = table_rows(hours)
    require(cells(head) == ["Day", "Opening hours"] and days)
    regular = []
    for pos, row in enumerate(days, 1):
        try:
            day, hours_text = cells(row)
            require(day and hours_text and "span=" not in row)
            regular.append(dict(day=day, hours=hours_text))
        except ValueError:
            skipped.append("Hours: " + (text(row)[:90] or f"row {pos}"))
    return dict(station=text(title), fees=fees, regular_hours=regular, notices=notices,
                conditions=conditions, site_details=site_details), skipped


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=600000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirected to a different source page")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("station", choices=STATIONS, type=station_key)
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        url += STATIONS[args.station][0] + "-transfer-station/"
        page = fetch_text(url)
        record, skipped = parse(page, args.station)
        meta = provenance(url, OWNER, licence="Copyright Waste Management NZ Limited")
        warning = WARNING
        if not record["regular_hours"]:
            warning += " Regular hours unknown. No readable hours rows."
        meta.update(currency="NZD", timezone="Pacific/Auckland", warning=warning,
                    price_rows=len(record["fees"]), hours_rows=len(record["regular_hours"]),
                    paging_complete=True, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        return result_envelope([record], meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        return error_envelope(code, str(exc) if code == 2 else "Cannot verify station schedule", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(m["source_url"], data["error"]["message"], file=sys.stderr)
    else:
        r, = data["results"]
        print(r["station"], OWNER, m["source_url"], m["retrieved_at"], sep=" | ")
        for detail in r["site_details"]:
            print(detail)
        print(m["warning"])
        if m["partial"]:
            print("Partial schedule. Skipped", m["skipped_count"], *m["skipped"], sep=" | ")
        print(m["hours_rows"], "hours rows (Pacific/Auckland)")
        for day in r["regular_hours"]:
            print(day["day"], day["hours"], sep=" | ")
        for notice in r["notices"]:
            print(notice["heading"], *notice["lines"], sep="\n")
        print(m["price_rows"], "price rows (NZD), one page")
        for fee in r["fees"]:
            print(fee["item"], *(k + " " + (v or "unknown") for k, v in fee["prices"].items()), sep=" | ")
        print(*r["conditions"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
