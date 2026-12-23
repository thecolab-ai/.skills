#!/usr/bin/env python3
"""Read NSW private, commercial and Port Kembla mooring fees."""
import argparse
from datetime import date, datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = ("https://www.nsw.gov.au/driving-boating-and-transport/using-waterways-boating-and-transport-information/"
       "mooring-type-licence-and-fees/mooring-fees-and-charges")
OWNER = "NSW Government"
CREDIT = "© State of New South Wales. For current information go to www.nsw.gov.au. CC BY 4.0, reformatted."
AREAS = ["High rate area (East Sydney Harbour)", "Medium rate area (Rest of Sydney & Pittwater)",
         "Low rate area (Rest of State)"]
TABLES = {
    "private": ("Private mooring fees", ["Vessel length", *AREAS]),
    "wait-list": ("Priority wait list fees", ["Priority wait list fees", *AREAS]),
    "port-kembla": ("Berthing fees – Port Kembla Boat Harbour", ["Vessel Length", "Amount"]),
    "commercial": ("Commercial mooring fees", ["Item", "Amount"]),
    "other": ("Other mooring fees", ["Item", "Amount"]),
}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(raw):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def fees(table, key, skipped):
    title, expected = TABLES[key]
    headings = [clean(s) for s in re.findall(r"<th>(.*?)</th>", table, re.S)]
    if headings != expected:
        raise ValueError(f"unverified {key} fee columns")
    body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
    rows = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    if not rows or len(rows) != table.count("<tr") - 1 or len(rows) != body.count("</tr>"):
        raise ValueError(f"incomplete {key} rows")
    for pos, row in enumerate(rows, 1):
        values = [clean(s) for s in re.findall(r"<td>(.*?)</td>", row, re.S)]
        extra = bool(values and values[0].startswith("Additional per metre"))
        price = (r"\+ " if extra else "") + r"\$(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?"
        if ("\ufffd" in row or len(values) != len(headings) or len(values) != row.count("<td") or not values[0]
                or not all(re.fullmatch(price, s) for s in values[1:])):
            skipped.append(f"{key} row {pos}: {clean(row)[:90]}")
            continue
        yield dict(table=key, title=title, item=values[0], fees=dict(zip(headings[1:], values[1:])))


def parse(page, today):
    if (not page.rstrip().endswith("</html>")
            or re.search(r"""rel=['"]next""", page, re.I)
            or re.findall(r'<link rel="canonical" href="([^"]+)"', page) != [URL]):
        raise ValueError("unexpected, incomplete or paged schedule")
    stamp, = re.findall(r'"dateModified":\s*"([^"]+)"', page)
    age = (today - date.fromisoformat(stamp)).days
    if age < 0:
        raise ValueError("future page date")
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    blocks = re.split(r"(<table\b.*?</table>)", main, flags=re.S)
    if any("\ufffd" in context for context in blocks[::2]):
        raise ValueError("unreadable schedule headings or terms")
    if main.count("<table") != len(TABLES) or len(blocks) != 2 * len(TABLES) + 1:
        raise ValueError("missing or unexpected mooring tables")
    results, skipped = [], []
    for key, before, table in zip(TABLES, blocks[:-1:2], blocks[1::2], strict=True):
        title, = re.findall(r'<div class="nsw-accordion__title[^"]*">([^<]+)</div>', before)
        if clean(title) != TABLES[key][0]:
            raise ValueError("unexpected mooring category")
        results.extend(fees(table, key, skipped))
    if not results:
        raise ValueError("no readable fees")
    notes = [clean(s) for s in re.findall(r"<li>(.*?)</li>", blocks[0].split("Private mooring fees</div>")[-1], re.S)]
    if not all(word in " ".join(notes) for word in ("GST", "Concession", "renewal")):
        raise ValueError("missing private renewal terms")
    concession, = re.findall(r"Concession holders get [^.]+nearest dollar\.", clean(blocks[-1]))
    review, = re.findall(r"Mooring fees are reviewed annually[^.]*\.", clean(blocks[-1]))
    warning = "No stated effective date. Page revision does not establish current fees or availability."
    if age > 365:
        warning += " Page over one year old, possibly stale."
    return results, dict(latest_data=stamp, warning=warning, annual_review=review,
                         private_renewal_notes=notes + [concession], partial=bool(skipped),
                         skipped_count=len(skipped), skipped=skipped)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("table", choices=TABLES, nargs="?", help="omit for the full schedule")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.nsw.gov.au"}, timeout=15, max_bytes=500000)
        results, details = parse(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        rows = [r for r in results if not args.table or r["table"] == args.table]
        meta = provenance(URL, OWNER, licence=CREDIT)
        meta.update(**details, currency="AUD", timezone="Australia/Sydney", paging_complete=True,
                    total=len(results) + details["skipped_count"], returned=len(rows))
        if not rows:
            return error_envelope(6, "No verified fees in the selected table.", meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing Australia/Sydney time zone"
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify mooring fees: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(OWNER, URL, CREDIT)
        print("{returned}/{total} items | AUD | page revised {latest_data} NSW | retrieved {retrieved_at}".format(**m))
        print(m["warning"], m["annual_review"])
        if m["partial"]:
            print("Partial, skipped", m["skipped_count"], *m["skipped"])
        title = None
        for row in data["results"]:
            if title != row["title"]:
                title = row["title"]
                print(title)
                if row["table"] == "private":
                    print(*m["private_renewal_notes"])
            print(row["item"], *(f"{name} {price}" for name, price in row["fees"].items()), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
