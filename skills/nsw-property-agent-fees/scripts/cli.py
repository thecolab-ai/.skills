#!/usr/bin/env python3
"""Read NSW property and stock agent fees by licence and transaction."""
import html
import unicodedata
import argparse
from collections import Counter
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

URL = ("https://www.nsw.gov.au/business-and-economy/licences-and-credentials/"
       "becoming-a-property-agent/property-and-stock-agents-fees")
OWNER = "NSW Government"
CREDIT = "© State of New South Wales. For current information go to www.nsw.gov.au. CC BY 4.0, reformatted."
SECTIONS = {
    "class-1": "Individual Class 1 licence fees",
    "class-2": "Individual class 2 licence fees",
    "certificate": "Certificate of registration fees",
    "category": "Fee to add a category to a licence or certificate",
    "corporation": "Corporation licence fees",
    "auctioneer": "Auctioneer accreditation fees",
}
PERIODS = ("1 year", "3 years", "5 years")
REGISTRATION = "Certificate of registration"
MONEY = r"\$(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{2})?"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def tables():
    for key in SECTIONS:
        if key in ("class-1", "class-2", "corporation"):
            kind = "corporation" if key == "corporation" else "Class " + key[-1]
            for action in ("Apply for a new", "Renew a", "Restore a"):
                fee = "Fixed Fee" if kind == "corporation" and action != "Apply for a new" else "Licence fee"
                yield key, f"{action} {kind} licence", "Licence period", fee, PERIODS
        elif key == "certificate":
            yield key, "Apply for a certificate of registration", "Application type", "Certificate fee", (
                "New certificate of registration (4 years)", "Certificate extension or restoration – exceptional circumstances")
            yield (key, "Renew a ‘Stock and station – stock only’ certificate of registration",
                   "Certificate period", "Certificate fee", PERIODS)
        elif key == "category":
            yield key, None, "Application type", None, (REGISTRATION, "Individual licence")
        else:
            yield key, None, "Application type", None, (REGISTRATION,)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(raw):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def damaged(raw):
    return "\ufffd" in unescape(raw) or re.search(
        r"<(?:s|del|strike)\b|line-through|<[^>]*?(?:\shidden(?=[\s=>])|display\s*:\s*none)", raw, re.I)


def fees(spec, before, table, skipped, missing):
    key, heading, label, component, expected = spec
    title = heading or SECTIONS[key]
    headings = [clean(h) for h in re.findall(r"<h[23]>(.*?)</h[23]>", before, re.S)]
    first = not heading or heading.startswith("Apply")
    if headings != ([SECTIONS[key]] if first else []) + ([heading] if heading else []):
        raise ValueError(f"unverified section for {title}")
    notes = [clean(p) for p in re.findall(r"<p>(.*?)</p>", before, re.S)]
    if first and heading and "mutual recognition" not in " ".join(notes):
        raise ValueError(f"missing application conditions for {title}")
    if key == "certificate" and first and not all(s in " ".join(notes) for s in ("not renewable", "exceptional circumstances")):
        raise ValueError("missing certificate restrictions")
    header, body = table.split("<tbody>")
    columns = [label, "Total fee"] + ([component] if component else []) + ["Processing fee (non-refundable)"]
    if damaged(header) or [clean(s) for s in re.findall(r"<th>(.*?)</th>", header, re.S)] != columns:
        raise ValueError(f"changed columns in {title}")
    rows = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    if "</tbody>" not in body or len(rows) != body.count("<tr") or len(rows) != body.count("</tr>"):
        raise ValueError(f"incomplete rows in {title}")
    items = [[clean(v) for v in re.findall(r"<td>(.*?)</td>", row, re.S)] for row in rows]
    counts = Counter(values[0] for values in items if values)
    for pos, (row, values) in enumerate(zip(rows, items), 1):
        item = values[0] if values else ""
        if (damaged(row) or len(values) != len(columns) or len(values) != row.count("<td")
                or item not in expected or counts[item] > 1
                or not re.fullmatch(MONEY + r"(?:, or " + MONEY + " if lodged online)?", values[1])
                or not all(re.fullmatch(MONEY, v) for v in values[2:])):
            skipped.append(f"{title} row {pos}: {item or 'unlabelled'}")
            continue
        yield dict(category=key, section=SECTIONS[key], transaction=title, notes=notes, item=item,
                   fees=dict(zip(columns[1:], values[1:])))
    for item in expected:
        if not counts[item]:
            missing.append(f"{title}: {item}")


def parse(page, today):
    if (not page.rstrip().endswith("</html>") or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)
            or re.findall(r'<link rel="canonical" href="([^"]+)"', page) != [URL]):
        raise ValueError("unexpected, incomplete or paged schedule")
    stamp, = re.findall(r'"dateModified":\s*"([^"]+)"', page)
    shown, = re.findall(r"<dt>Last updated:</dt>\s*<dd>([^<]+)</dd>", page)
    updated = datetime.strptime(shown, "%d %B %Y").date()
    if updated > today or date.fromisoformat(stamp) > today:
        raise ValueError("future page date")
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    _, body = main.split("<h2>How to lodge your application</h2>")
    intro, body = body.split("<h2>" + SECTIONS["class-1"] + "</h2>")
    if damaged(intro):
        raise ValueError("unreadable general terms")
    notes = [clean(p) for p in re.findall(r"<p>(.*?)</p>", intro, re.S)]
    terms = " ".join(notes)
    if not all(s in terms for s in ("discount", "Compensation Fund", "will not be refunded")):
        raise ValueError("incomplete fee conditions")
    (year, end), = re.findall(r"valid for the (20\d\d)-(\d\d) financial year", terms)
    if int(end) != (int(year)+1) % 100:
        raise ValueError("unexpected financial year")
    active = date(int(year), 7, 1) <= today <= date(int(year)+1, 6, 30)
    specs = list(tables())
    parts = re.split(r"(<table\b.*?</table>)", "<h2>" + SECTIONS["class-1"] + "</h2>" + body, flags=re.S)
    if main.count("<table") != len(specs) or len(parts) != 2 * len(specs) + 1:
        raise ValueError("missing or unexpected table")
    rows, skipped, missing = [], [], []
    for spec, before, table in zip(specs, parts[:-1:2], parts[1::2], strict=True):
        if damaged(before):
            raise ValueError("unreadable heading or conditions")
        rows.extend(fees(spec, before, table, skipped, missing))
    if not rows:
        raise ValueError("no readable fees")
    warning = "Use published totals as printed. Online totals may differ from the general discount wording."
    if not active:
        warning += " Outside stated financial year. Current rates unknown."
    return rows, dict(latest_data=updated.isoformat(), page_modified=stamp, financial_year=f"{year}-{end}",
                      terms=notes, outside_period=not active, warning=warning, partial=bool(skipped or missing), missing=missing,
                      skipped_count=len(skipped), skipped=skipped)


def fold(text):
    return plain(text)


def matches(row, term):
    label = fold(row["transaction"] + " " + row["item"])
    # "new" is also a substring of "renew".
    if "new" in term.split() and "new" not in label.split():
        return False
    if term in label:
        return True

    def words(value):
        value = re.sub(r"\b(\d+) years?\b", r"\1year", value)
        value = re.sub(r"\bclass (\d+)\b", r"class\1", value)
        aliases = {"renewal": "renew", "restoration": "restore"}
        return {aliases.get(w, w) for w in re.findall(r"\w+", value)}

    query = words(term)
    return bool(query) and query <= words(label)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("category", choices=SECTIONS, nargs="?", help="omit for the full schedule")
    parser.add_argument("--match", help="transaction or item text, e.g. 'renewal 3 years'")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = fold(args.match or "")
        if args.match is not None and not term:
            raise Invalid("Enter a non-blank search")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.nsw.gov.au"}, timeout=15,
                                           max_bytes=500000, expect_json=False)
        if final != URL:
            raise ValueError("unexpected fee schedule redirect")
        page = raw.decode("utf-8", "replace")
        results, details = parse(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        rows = [r for r in results if (not args.category or r["category"] == args.category)
                and matches(r, term)]
        meta = provenance(URL, OWNER, licence=CREDIT)
        meta.update(**details, currency="AUD", timezone="Australia/Sydney", paging_complete=True,
                    total=len(results) + details["skipped_count"], returned=len(rows))
        if not rows:
            return error_envelope(6 if details["partial"] else 2, "No verified matching fees.", meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing Australia/Sydney time zone"
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify agent fees: {exc}"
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
        print("{returned}/{total} | AUD | {financial_year} | updated {latest_data} NSW | retrieved {retrieved_at}".format(**m))
        print(m["warning"], *m["terms"], sep="\n")
        if m["partial"]:
            print("Partial, skipped", m["skipped_count"], *m["skipped"])
            if m["missing"]:
                print("Missing terms", *m["missing"])
        title = None
        for row in data["results"]:
            if title != row["transaction"]:
                title = row["transaction"]
                print(title, *row["notes"], sep="\n")
            print(row["item"], *(f"{name} {price}" for name, price in row["fees"].items()), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
