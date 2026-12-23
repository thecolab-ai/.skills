#!/usr/bin/env python3
"""Find premises in the WA Pharmacy Registration Board register."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "pharmacyboardwa.com.au"
URL = "https://" + HOST + "/premises-register/"
OWNER = "Pharmacy Registration Board of Western Australia"
LICENCE = "© PRBWA 2025. All Rights Reserved."
AWST = timezone(timedelta(hours=8))
COLUMNS = ["Pharmacy Name & Address", "Pharmacist with Overall Responsibility", "Ownership",
           "Proprietary Interests", "Conditions"]
NOTE = ("Register generation date only. Individual update dates, opening hours and services unknown. "
        "A blank Conditions cell provides no details.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def premise(cell, flag):
    parts = [clean(part) for part in re.split(r"<br\s*/?>", cell)]
    # Empty shopping-centre lines occur before standalone street addresses.
    parts = parts[:1] + [v for v in parts[1:-2] if v] + parts[-2:]
    if not 4 <= len(parts) <= 6 or not all(parts) or "<strong>" not in cell:
        raise ValueError("Unexpected premises address layout")
    location = re.fullmatch(r"(.+?)(?: (WA|VIC|NSW|SA|QLD|TAS|ACT|NT))? ([0-9]{4})", parts[-2])
    if not location or not re.fullmatch(r"Tel: *[0-9 ()+-]*", parts[-1]) or flag not in ("", "Yes"):
        raise ValueError("Unexpected locality, phone or conditions field")
    return dict(name=parts[0], address=", ".join(parts[1:-1]), suburb=location[1],
                state=location[2], postcode=location[3], phone=parts[-1][4:].strip() or None,
                conditions_flag=flag or None)


def parse(page, today):
    tables = re.findall(r'<table id="pr_bordertable"[^>]*>(.*?)</table>', page, re.S)
    stamp = re.search(r"Register generated on (\w+ [0-9]+, [0-9]{4}),", page)
    if len(tables) != 1 or not stamp or "</html>" not in page:
        raise ValueError("Missing or incomplete premises register")
    generated = datetime.strptime(stamp[1], "%B %d, %Y").date()
    if not 0 <= (today - generated).days <= 2:
        raise ValueError("Stale or future register generation date")
    table = tables[0]
    headings = [clean(v) for v in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    body = re.search(r"<tbody>(.*?)</tbody>", table, re.S)
    if (headings != COLUMNS or not body or table.lower().count("<tbody") != 1
            or table.lower().count("</tbody") != 1):
        raise ValueError("Changed register columns")
    rows = []
    for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", body[1], re.S):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S)
        if len(cells) != len(COLUMNS):
            raise ValueError("Incomplete register row")
        rows.append(premise(cells[0], clean(cells[-1])))
    # The table has exactly one header row in addition to the premises.
    if (not rows or table.lower().count("<tr") != len(rows) + 1
            or table.lower().count("</tr>") != len(rows) + 1
            or table.lower().count("<td") != len(rows) * len(COLUMNS)
            or len(rows) != len({(r["name"], r["address"]) for r in rows})):
        raise ValueError("Missing, repeated or incomplete premises records")
    return generated.isoformat(), rows


def normal(value):
    return " ".join(value.casefold().split())


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="Part of the pharmacy name")
    parser.add_argument("--suburb", help="Full listed suburb")
    parser.add_argument("--postcode", help="Four-digit postcode")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        filters = [v for v in (args.name, args.suburb, args.postcode) if v is not None]
        if not filters or not all(normal(v) for v in filters):
            raise Invalid("Supply a nonblank --name, --suburb or --postcode")
        if args.postcode and not re.fullmatch(r"[0-9]{4}", args.postcode):
            raise Invalid("Expected four postcode digits")
        data, _, final = nzfetch.fetch_bytes(URL, timeout=15, max_bytes=2_000_000, allowed_hosts=[HOST])
        if final != URL:
            raise ValueError("Unexpected register redirect")
        stamp, rows = parse(data.decode("utf-8"), datetime.now(AWST).date())
        matches = [r for r in rows
                   if (not args.name or normal(args.name) in normal(r["name"]))
                   and (not args.suburb or normal(args.suburb) == normal(r["suburb"]))
                   and (not args.postcode or args.postcode == r["postcode"])]
        if not matches:
            raise Invalid("No matching premises on this register page. Check the listed name or locality.")
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(total=len(rows), matches=len(matches), paging_complete=True, note=NOTE)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER, licence=LICENCE))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, str(exc), provenance(URL, OWNER, licence=LICENCE))


def main(argv):
    result = run(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], URL, file=sys.stderr)
    else:
        print(LICENCE, URL, "retrieved", meta["retrieved_at"])
        print("Generated {latest_data} • {matches} matches of {total} premises".format(**meta))
        print(NOTE)
        for row in result["results"]:
            print(row["name"], row["address"], "Tel", row["phone"] or "unknown",
                  "Conditions", row["conditions_flag"] or "unknown", sep=" • ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
