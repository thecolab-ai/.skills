#!/usr/bin/env python3
"""Read NSW licence, test, photo card and mobility permit fee tables."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "State of New South Wales"
URL = "https://www.nsw.gov.au/driving-boating-and-transport/driver-and-rider-licences/fees"
CREDIT = "© State of New South Wales. For current information go to www.nsw.gov.au."
TABLE = r'<table class="table nsw-table[^>]*>.*?</table>'
PRICE = ["Item", "Amount"]
# Number of AUD amounts in each row, including duration and concession variants.
LAYOUTS = {
    "licence": ("Driver, rider and heavy vehicle licence fees", PRICE, [1, 1, 1, 1, 4, 1, 3, 1]),
    "tests": ("Test fees", PRICE, [1] * 6),
    "photo": ("NSW Photo Card fees", ["Customer type", "Issue", "Renewal", "Replacement"], [3, 5, 5, 3]),
    "training": ("Motorcycle Rider Training Scheme fees", PRICE, [1] * 3),
    "exemptions": ("Exemption letter fees for provisional licences", PRICE, [1, 1]),
    "mobility": ("Mobility parking permits", ["Item", "New/Renew", "Replacement"], [4, 4, 3]),
}
class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def parse(doc, section, meta):
    if "</html>" not in doc or "\ufffd" in doc or 'rel="next"' in doc:
        raise ValueError("incomplete or changed page")
    stamp, = set(re.findall(r"All fees are effective (\d+ \w+ \d{4})\.", doc))
    effective = datetime.strptime(stamp, "%d %B %Y").date()
    age = (datetime.now(ZoneInfo("Australia/Sydney")).date() - effective).days
    if age < 0:
        raise ValueError("future fees")
    title, header, counts = LAYOUTS[section]
    blocks = [part.split("</h2>", 1) for part in re.split(r"<h2\b[^>]*>", doc)[1:]]
    block, = [body for heading, body in blocks if clean(heading) == title]
    table, = re.findall(TABLE, block, re.S)
    notes = clean(block.replace(table, ""))
    if not notes or (section == "mobility" and "There is no cost" not in notes):
        raise ValueError("missing fee conditions")
    rows = [[clean(c.replace("</li><li", "</li> / <li")) for c in re.findall(
        r"<t[dh]\b[^>]*>(.*?)</t[dh]>", tr, re.S)] for tr in re.findall(r"<tr>(.*?)</tr>", table, re.S)]
    if not rows or rows[0] != header or len(rows) != len(counts) + 1 or table.count("<tr") != len(rows):
        raise ValueError("unexpected fee table")
    results = []
    for row, count in zip(rows[1:], counts):
        if (len(row) != len(header) or not row[0] or any("$" not in v for v in row[1:])
                or sum(v.count("$") for v in row) != count
                or len(re.findall(r"\$\d+(?:\.\d{2})?(?=\s|\)|$)", " ".join(row))) != count):
            raise ValueError("missing fee or changed layout")
        results.append(dict(item=row[0], fees=dict(zip(header[1:], row[1:]))))
    if len({r["item"] for r in results}) != len(results):
        raise ValueError("duplicate fee item")
    if section == "licence" and ("10-year licences only" not in table or "21 to 44" not in table):
        raise ValueError("check ten-year restrictions on page")
    if section == "tests" and ("unlimited attempts" not in table or table.count("each attempt") != 5):
        raise ValueError("check fee per attempt on page")
    meta.update(latest_data=effective.isoformat(), date_basis="fees effective in NSW", currency="AUD",
                attribution=CREDIT, section=title, notes=notes, total=len(results), paging_complete=True,
                warning="Schedule over a year old. Verify before quoting." if age >= 365 else None)
    return result_envelope(results, meta)


def display(result):
    m = result["meta"]
    print(m["section"], "| AUD effective", m["latest_data"], "|", m["total"], "items")
    if m["warning"]:
        print(m["warning"])
    print(m["notes"])
    for row in result["results"]:
        print(row["item"], "|", " | ".join(f"{key} {amount}" for key, amount in row["fees"].items()))
    print(CREDIT, "| retrieved", m["retrieved_at"], URL)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", choices=LAYOUTS)
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="CC BY 4.0 with exceptions")
    retry = None
    try:
        args = parser.parse_args(argv)
        doc = nzfetch.fetch_text(URL, allowed_hosts={"www.nsw.gov.au"}, timeout=12, max_bytes=1_000_000)
        meta = provenance(URL, OWNER, licence="CC BY 4.0 with exceptions")
        result = parse(doc, args.section, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        message, retry = f"NSW licence fee page request failed: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        code, message = 6, f"invalid NSW licence fee page: {exc}"
    else:
        if "--json" in argv:
            print(json.dumps(result, ensure_ascii=False))
        else:
            display(result)
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
