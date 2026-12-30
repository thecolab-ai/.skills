#!/usr/bin/env python3
"""Read NSW RFS council fire permit flags, Rural Fire districts only."""
import html
import unicodedata
import argparse
import json
import re
import sys
from datetime import datetime, timedelta
from html import unescape
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

NEXT_PAGE = re.compile(r"""\brel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=\s|["'])|next(?=\s|>))""", re.I)

SOURCE = "https://www.rfs.nsw.gov.au/fire-information/bush-fire-danger-period"
OWNER = "NSW Rural Fire Service"
ZONE = "Australia/Sydney"
LICENCE = "NSW RFS copyright and disclaimer. No redistribution or commercial use without permission."
CREDIT = "© State of New South Wales (NSW Rural Fire Service). For current information go to www.rfs.nsw.gov.au."
COUNT = 129
SCOPE = "Where fire permits are required in RFS districts"
EXCLUSION = "Permits are required at all times within Fire and Rescue districts."
NOTICE = (f"RFS districts only. {EXCLUSION} Council flags cannot identify a property's district. "
          "Activity-specific exceptions and additional requirements exist. "
          "Total Fire Bans suspend permits. A No flag does not give permission to burn.")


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


def clean(html):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", html)).split())


def council_key(name):
    label = plain(name).removesuffix(" council").removeprefix("city of ")
    return re.sub(r" (?:city|regional|shire)$", "", label)


def parse(page, today, details=None):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    if ("</html>" not in page or "\ufffd" in page or NEXT_PAGE.search(page)
            or page.count('id="council-permit-table"') != 1):
        raise ValueError("Incomplete or changed RFS page")
    stamp, = re.findall(r'<meta name="DCTERMS.date.modified" content="([^"]+)"', page)
    modified = datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").date()
    if modified > today:
        raise ValueError("Future RFS page modification date")
    before, after = page.split('<table id="council-permit-table">')
    heading = clean(before.rsplit("<h2>", 1)[-1])
    context = clean(before)
    if not heading.startswith(SCOPE + " " + EXCLUSION) or "permit is automatically suspended" not in context:
        raise ValueError("Changed RFS district scope or ban conditions")
    period = re.findall(r"The statutory Bush Fire Danger Period runs from [^.]+\.", context)
    if period and (len(period) != 1 or "may vary due to local conditions" not in period[0]):
        raise ValueError("Changed statutory period qualification")
    table, end, _ = after.partition("</table>")
    if not end or "<table" in table:
        raise ValueError("Incomplete permit table")
    header, *rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if (re.findall(r"<th>(.*?)</th>", header, re.S) != ["Council name", "Fire Permit required"]
            or len(rows) != COUNT or table.count("<tr") != COUNT + 1):
        raise ValueError("Unexpected council count or headings")
    results = []
    labels = set()
    skipped = []
    missing_label = False
    for index, row in enumerate(rows, 1):
        first = re.match(r"\s*<td\b[^>]*>(.*?)</td>", row, re.S)
        name = clean(first[1]) if first else ""
        key = plain(name)
        if key in labels:
            raise ValueError("Duplicate council label")
        if not key or key in ("yes", "no"):
            missing_label = True
            skipped.append(f"council row {index}")
            continue
        labels.add(key)
        match = re.fullmatch(r'\s*<td>([^<>]+)</td>\s*<td class="(yes|no)">(Yes|No)</td>\s*', row)
        if not match or match[2] != match[3].lower():
            skipped.append(name)
            continue
        results.append(dict(council=name, rfs_district_fire_permit_required=match[3]))
    if not results:
        raise ValueError("No verifiable council flags")
    if details is not None:
        details.update(skipped=skipped, skipped_count=len(skipped), missing_label=missing_label)
        if period:
            details["statutory_period"] = period[0]
    return modified.isoformat(), results


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.rfs.nsw.gov.au"}, timeout=12, max_bytes=700000,
        expect_json=False)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source or filters")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--council", help="RFS label or unambiguous council name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.council is not None and not plain(args.council):
            raise InputError("Supply the council name")
        page = fetch(SOURCE)
        today = datetime.now(ZoneInfo(ZONE)).date()
        details = {}
        stamp, rows = parse(page, today, details)
        missing_label = details.pop("missing_label")
        skipped = details["skipped"]
        warning = NOTICE
        if "statutory_period" in details:
            warning += " " + details["statutory_period"]
        if skipped:
            warning += f" Skipped {len(skipped)} unverifiable flags: {', '.join(skipped)}."
        if today - datetime.fromisoformat(stamp).date() > timedelta(days=190):
            warning += " Page over 190 days old. Current permit requirements unknown."
        selected = rows
        if args.council:
            query = plain(args.council)
            selected = [r for r in rows if query == plain(r["council"])]
            if not selected:
                key = council_key(query)
                if missing_label or any(council_key(name) == key for name in skipped):
                    raise ValueError(warning)
                selected = [r for r in rows if key == council_key(r["council"])]
            if len(selected) > 1:
                raise InputError("Ambiguous council. Use the full RFS table label.")
            if not selected and skipped:
                raise ValueError(warning)
            if not selected:
                raise InputError("Unknown council. Use the full RFS table label.")
        meta = provenance(SOURCE, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(scope=SCOPE, time_zone=ZONE, total=COUNT, returned=len(selected),
                    paging_complete=True, attribution=CREDIT, warning=warning,
                    date_basis="Page modification date only. Individual flag dates unknown.", **details)
        return result_envelope(selected, meta)
    except (ValueError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        prefix = {4: "network error: ", 5: "network error: ", 6: "Check RFS permit table: "}.get(code, "")
        return error_envelope(code, prefix + str(exc), provenance(SOURCE, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{SCOPE} | {meta['returned']} of {meta['total']} council rows")
        print(f"Page modified {meta['latest_data']} NSW | individual dates unknown | retrieved {meta['retrieved_at']}")
        print(meta["warning"], CREDIT, LICENCE, SOURCE, sep="\n")
        for r in data["results"]:
            print(f"{r['council']} | Fire Permit required | {r['rfs_district_fire_permit_required']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
