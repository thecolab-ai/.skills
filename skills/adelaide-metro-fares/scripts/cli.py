#!/usr/bin/env python3
"""Read Adelaide Metro's metro fare tables and travel periods."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Adelaide Metro – Department for Infrastructure and Transport, South Australia"
HOST = "www.adelaidemetro.com.au"
URL = "https://www.adelaidemetro.com.au/fares-and-passes/adelaide-metro-fares"
ZONE = "Australia/Adelaide"
LICENCE = "CC BY 3.0 Australia with exceptions"
NOTE = ("Published prices only. Current validity and eligibility unknown. Preserve the printed peak and "
        "off-peak rules. Do not infer the fare at unresolved boundaries, if any.")
PRODUCTS = {
    "regular": ["Regular metroCARD (rechargeable)", "Tap and Pay", "Buy & Go Singletrip", "Singletrip*",
                "Daytrip*", "Buy & Go Daytrip", "3-Day Visitor Pass", "Regular 14-Day Pass", "Regular 28-Day Pass"],
    "concession": ["Concession metroCARD (rechargeable)", "Buy & Go Concession Singletrip",
                   "Concession Singletrip*", "Concession Daytrip*", "Buy & Go Concession Daytrip",
                   "Concession 14-Day Pass", "Concession 28-Day Pass", "Seniors Card"],
    "student": ["Student metroCARD (rechargeable)", "Buy & Go Student Singletrip", "Student Singletrip*",
                "Student Daytrip*", "Buy & Go Student Daytrip", "Student 28-Day Pass"],
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def one(pattern, text):
    value, = re.findall(pattern, text, re.S)
    return value


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def table(group, section, skipped):
    head, body, footnote = one(r'<thead>(.*?)</thead>\s*<tbody>(.*?)</tbody>\s*</table>\s*<p>(.*?)</p>', section)
    headers = re.findall(r'<th\b[^>]*\bid="([^"]+)"[^>]*>(.*?)</th>', head, re.S)
    if [clean(h) for _, h in headers] != ["Fare type", "Peak travel time", "Off-peak travel time"]:
        raise ValueError("Unexpected peak or off-peak columns")
    ids = [key for key, _ in headers]
    note = clean(footnote)
    if len(set(ids)) != 3 or not note.startswith("*") or "card fee" not in note:
        raise ValueError("Missing card fee note or duplicate headings")
    blocks = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    if len(blocks) != len(PRODUCTS[group]) or body.count("<tr") != len(blocks):
        raise ValueError("Incomplete or changed fare table")
    rows = []
    for expected, block in zip(PRODUCTS[group], blocks):
        cells = re.findall(r"<td\b([^>]*)>(.*?)</td>", block, re.S)
        if len(cells) != block.count("<td") or "rowspan" in block:
            raise ValueError("Malformed fare row")
        links = [one(r'headers="([^"]+)"', attrs) for attrs, _ in cells]
        labels = [clean(body) for _, body in cells]
        if not labels or labels[0] != expected:
            raise ValueError("Changed product name")
        peak = off_peak = flat = None
        if links == ids and "colspan" not in block:
            peak, off_peak = labels[1:]
        elif (links == [ids[0], " ".join(ids[1:])] and block.count("colspan") == 1
              and 'colspan="2"' in cells[1][0]):
            flat = labels[1]
        else:
            raise ValueError("Unrecognised fare columns")
        if not all(re.fullmatch(r"\$[0-9]+\.[0-9]{2}|FREE", p) for p in labels[1:]):
            skipped.append((group, expected))
            continue
        rows.append(dict(group=group, product=expected, peak=peak, off_peak=off_peak, both_periods=flat,
                         fee_note=note if expected.endswith("*") else None))
    return rows


def periods(page):
    section = page.split("When are peak and off-peak travel times?")
    if len(section) != 2:
        raise ValueError("Missing travel period rules")
    peak, off = one(r"<strong>Peak</strong>:</p>\s*<ul[^>]*>(.*?)</ul>\s*"
                    r"<p><strong>Off-peak</strong></p>\s*<ul[^>]*>(.*?)</ul>", section[1])
    output = {}
    for kind, body in (("peak", peak), ("off_peak", off)):
        lines = [clean(s) for s in re.findall(r"<li>(.*?)</li>", body, re.S)]
        if len(lines) != 3 or body.count("<li") != 3 or not all(lines):
            raise ValueError("Incomplete peak travel rules")
        output[kind] = lines
    return output


def parse(page, args, meta):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "</html>" not in page or "\ufffd" in page or 'rel="next"' in page:
        raise ValueError("Incomplete or paginated fare page")
    raw = one(r'<meta property="article:modified_time" content="([^"]+)"', page)
    stamp = datetime.fromisoformat(raw)
    now = datetime.now(ZoneInfo(ZONE))
    if stamp.tzinfo is None or stamp > now or stamp.utcoffset() != stamp.astimezone(now.tzinfo).utcoffset():
        raise ValueError("Invalid page timestamp")
    sections = re.split(r'<h2[^>]*>(Regular|Concession|Student|Regional) fares</h2>', page)
    if sections[1::2] != ["Regular", "Concession", "Student", "Regional"] or page.count("Peak travel time") != 3:
        raise ValueError("Missing or repeated fare headings")
    rows, skipped = [], []
    for group, section in zip(PRODUCTS, sections[2:7:2]):
        rows.extend(table(group, section, skipped))

    def matches(group, product):
        return ((not args.group or group == args.group)
                and (not args.product or args.product.casefold() in product.casefold()))

    selected = [r for r in rows if matches(r["group"], r["product"])]
    names = [name for _, name in skipped]
    warning = NOTE
    if names:
        warning += f" Partial tables. Skipped {len(names)} fares with unknown prices: {', '.join(names)}."
    meta.update(latest_data=raw, page_modified=raw, effective_date=None, currency="AUD", timezone=ZONE,
                total=len(rows) + len(skipped), returned=len(selected), paging_complete=True,
                partial=bool(skipped), skipped_count=len(names), skipped=names, travel_periods=periods(page),
                page_over_year_old=(now.date() - stamp.date()).days > 365, warning=warning)
    if not selected:
        if not rows or any(matches(group, name) for group, name in skipped):
            return error_envelope(6, "Matching price unknown. " + warning, meta)
        return error_envelope(2, "No matching fare in the published tables. Price unknown", meta)
    return result_envelope(selected, meta)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--group", choices=PRODUCTS, help="published table")
    parser.add_argument("--product", type=str.strip, help="part of a fare name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.product == "":
            raise InputError("Provide a nonblank fare name")
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000)
        return parse(page, args, provenance(URL, OWNER, licence=LICENCE))
    except InputError as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing Adelaide time zone data"
    except nzfetch.FetchError as exc:
        blocked = isinstance(exc, nzfetch.Blocked) or getattr(exc, "status", None) == 405
        message = f"network error: {exc}"
        if blocked and not isinstance(exc, nzfetch.RateLimited):
            message += ". Adelaide Metro can refuse cloud connections. Try a home connection."
        return error_envelope(4 if blocked else 5, message, provenance(URL, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        code, message = 6, f"Cannot verify Adelaide fares: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | retrieved {meta['retrieved_at']} | {URL}")
        print(f"Page modified {meta['page_modified']} | {meta['returned']} of {meta['total']} fares | AUD | {ZONE}")
        if meta["page_over_year_old"]:
            print("Page modification date is over a year old")
        print(meta["warning"])
        for label, rules in meta["travel_periods"].items():
            print(label.replace("_", "-"), *rules, sep=" | ")
        for row in data["results"]:
            price = row["both_periods"] or "peak {peak} / off-peak {off_peak}".format(**row)
            print(row["group"], row["product"], price, sep=" | ")
            if row["fee_note"]:
                print(row["fee_note"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
