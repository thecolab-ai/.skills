#!/usr/bin/env python3
"""Read NSW 2027 state election disclosures by donor location."""
import html
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "elections.nsw.gov.au"
BASE = "https://" + HOST
URL = BASE + "/electoral-funding"
INDEX = URL + "/disclosures/view-disclosures/nsw-state-election-donations"
OWNER = "NSW Electoral Commission"
LICENCE = "© State of New South Wales through the NSW Electoral Commission. CC BY 4.0 with exceptions. Selected and reformatted."
TITLE = "2027 NSW State election - Pre-election donations by donor location"
MONEY = r"((?:0|[1-9]\d{0,2}(?:,\d{3})*)\.\d{2})"
POPUP = re.compile(r"<strong>([^<>]+)</strong> : <br>Amount: \$" + MONEY +
                   r" <br>Number of Donations: (\d+) <br>Average Donation: \$" + MONEY + "<br>")


def read_page(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if final.partition("#")[0].rstrip("/") != url.rstrip("/"):
        raise ValueError("Unexpected source redirect")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch():
    page = read_page(INDEX, allowed_hosts={HOST}, timeout=15, max_bytes=500_000)
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if "between 1 October 2026 and 13 March 2027" not in page:
        raise ValueError("Disclosure period changed")
    path, = re.findall(r'\shref="(/getmedia/[a-f0-9-]+/2027-sge-disclosures-heatmap[-\d]*\.html)"', page)
    return read_page(BASE + path, allowed_hosts={HOST}, timeout=22, max_bytes=9_000_000)


def parse_decimal(value):
    try:
        return Decimal(value)
    except InvalidOperation:
        # An out-of-range exponent invalidates this cell, not the other districts.
        return None


def widgets(page):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if (not re.search(r"<h1>\s*" + re.escape(TITLE) + r"\s*</h1>", page) or "</html>" not in page
            or re.search(r"""\brel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'>/])""", page, re.I)):
        raise ValueError("Wrong election or incomplete dashboard")
    stamp, = re.findall(r"Last page reload: <strong>([^<]+)</strong>", page)
    reload = datetime.fromisoformat(stamp)
    # No zone on the reload stamp. Allow NSW's latest local calendar day.
    if not "2026-10-01" <= reload.date().isoformat() <= datetime.now(timezone(timedelta(hours=11))).date().isoformat():
        raise ValueError("Reload date outside the disclosure period or in the future")
    blocks = re.findall(r'<script type="application/json" data-for="[^"]+">(.*?)</script>', page, re.S)
    # Read the two embedded data objects without loading or running any scripts.
    leaflet, table = [json.loads(x, parse_float=parse_decimal)["x"] for x in blocks]
    polygon, = [c["args"] for c in leaflet["calls"] if c["method"] == "addPolygons"]
    labels = polygon[6]
    if not labels or not isinstance(labels, list) or len(labels) != len(polygon[0]):
        raise ValueError("Incomplete map labels")
    names, amounts, counts = table["data"]
    if not names or not all(isinstance(a, list) and len(a) == len(names) for a in (names, amounts, counts)):
        raise ValueError("Incomplete table columns")
    headers = re.findall(r"<th>(.*?)</th>", table["container"], re.S)
    if headers[:4] != ["District", "Amount", "No. of Donations", "Total Donations"] or len(headers) != 6:
        raise ValueError("Changed district table")
    if not re.fullmatch(r"\$" + MONEY, headers[4]) or not re.fullmatch(r"\d{1,3}(?:,\d{3})*", headers[5]):
        raise ValueError("Changed total amounts")
    return stamp, labels, list(zip(names, amounts, counts)), headers[4][1:].replace(",", ""), int(headers[5].replace(",", ""))


def district(name, names):
    if not isinstance(name, str) or not re.fullmatch(r"[a-z]+(?: [a-z]+)*", plain(name)):
        return None
    # Join the map and table on normalised text, preserving the first printed spelling.
    return names.setdefault(plain(name), " ".join(html.unescape(name).split()))


def reports(page):
    stamp, labels, table, total, count = widgets(page)
    skipped, warnings = [], []
    if (datetime.now(timezone.utc).date() - datetime.fromisoformat(stamp).date()).days > 7:
        warnings.append("Reload more than seven days old. Treat as a historical snapshot.")
    mapped, tabulated, names = {}, {}, {}
    for pos, raw in enumerate(labels, 1):
        label = re.match(r"<strong>([^<>]+)</strong>", raw) if isinstance(raw, str) else None
        name = district(label[1], names) if label else None
        if not name or plain(name) == "interstate":
            skipped.append(f"Map label {pos}")
            continue
        # Keep a bad popup attached to its district. Otherwise the matching
        # table row looks unmapped and the district gets counted twice.
        entries = mapped.setdefault(name, [])
        m = POPUP.fullmatch(raw)
        try:
            number = int(m[3]) if m else None
        except ValueError:
            number = None
        if number is None:
            entries.append(None)
            continue
        amount, average = m[2].replace(",", ""), m[4].replace(",", "")
        if ((not number and (amount != "0.00" or average != "0.00"))
                or (number and abs(Decimal(amount) / number - Decimal(average)) > Decimal("0.005"))):
            entries.append(None)
            continue
        entries.append((amount, number, average))
    for pos, (label, amount, number) in enumerate(table, 1):
        name = district(label, names)
        if not name:
            skipped.append(f"Table row {pos}")
            continue
        valid = (type(amount) in (int, Decimal) and 0 <= amount < 10**14
                 and Decimal(amount).as_tuple().exponent >= -2 and type(number) is int and number >= 0
                 and (number > 0 or amount == 0))
        tabulated.setdefault(name, []).append((f"{amount:.2f}", number) if valid else None)
    if not any(any(entries) for entries in mapped.values()) or not tabulated:
        raise ValueError("No readable map or table records")
    if any(len(x) != 1 or x[0] is None for x in tabulated.values()) or (
            sum(Decimal(x[0][0]) for x in tabulated.values()) != Decimal(total)
            or sum(x[0][1] for x in tabulated.values()) != count):
        warnings.append("District table does not reconcile to the published totals")
    rows = []
    for name in dict.fromkeys([*mapped, *tabulated]):
        a, b = mapped.get(name, []), tabulated.get(name, [])
        if (len(a) > 1 or len(b) > 1 or None in a or None in b
                or (a and b and a[0][:2] != b[0]) or (not a and plain(name) != "interstate")
                or (not b and a[0] != ("0.00", 0, "0.00"))):
            skipped.append(name)
            continue
        amount, number = b[0] if b else a[0][:2]
        rows.append(dict(donor_location=name, amount_aud=amount, donations=number,
                         average_aud=a[0][2] if a else None, in_table=bool(b), on_map=bool(a)))
    if not rows:
        raise ValueError("No matching records across the two sources")
    return stamp, rows, skipped, warnings, total, count


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("location", nargs="?", help="Exact donor district, or Interstate")
    target.add_argument("--all", action="store_true", help="List every readable donor location")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if not args.all and not plain(args.location):
            raise Invalid("Give a district name or Interstate")
        stamp, rows, skipped, warnings, total, count = reports(fetch())
        matches = rows if args.all else [r for r in rows if plain(r["donor_location"]) == plain(args.location)]
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp[:10])
        meta.update(dashboard=TITLE, reload=stamp, reload_zone=None, period_start="2026-10-01",
                    licence_url="https://creativecommons.org/licenses/by/4.0/",
                    period_end="2027-03-13", table_total_aud=total, table_donations=count,
                    scope="Published donor locations only. Unmapped donations can be excluded. Recipient unknown.",
                    total=len(rows), returned=len(matches), paging_complete=True, partial=bool(skipped or warnings),
                    skipped_count=len(skipped), skipped=skipped, warnings=warnings)
        if not matches:
            if meta["partial"]:
                return error_envelope(6, "Location unavailable in incomplete results", meta)
            return error_envelope(2, "Unknown donor district. Use a district name or Interstate.", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify NSW donation dashboard: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(LICENCE, URL, m["licence_url"])
        print(TITLE, "reload", m["reload"], "(zone unknown), retrieved", m["retrieved_at"])
        print(m["scope"], "Showing", m["returned"], "of", m["total"], "readable locations")
        if m["partial"]:
            print("Partial.", m["warnings"], "Skipped", m["skipped"])
        print("Published table total", m["table_donations"], "donations, AUD", m["table_total_aud"])
        for row in data["results"]:
            print(row["donor_location"], row["donations"], "donations, AUD", row["amount_aud"],
                  "average AUD", row["average_aud"] or "unknown",
                  "(map only)" if not row["in_table"] else "(table only)" if not row["on_map"] else "")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
