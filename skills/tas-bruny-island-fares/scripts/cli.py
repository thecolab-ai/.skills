#!/usr/bin/env python3
"""Read Bruny Island visitor return fares from Island Connections."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Island Connections Bruny Island"
URL = "https://www.islandconnections.com.au/bruny-island/ferry-information/bruny-island-ferry-fares/"
TABLES = {
    "visitor": ("Visitor fare category", 12),
    "concessions": ("Australian Commonwealth Concession Fares*", 2),
    "wide": ("Fares for Vehicles wider than 3.0m", 6),
}
COLUMNS = ["Regular return fares (28 Sept - 30 Nov)", "Regular return fares (1 Dec - Apr)",
           "Saver return fares"]
CONDITIONS = (
    "Visitor return fares. AUD assumed. Regular peak pricing December 2026 to April 2027 only. "
    "No later amounts confirmed. Saver applies at designated times at the ticket booth. "
    "Booth arrival time determines the fare level, not the time of joining the queue. "
    "Pre-purchase gives no fixed sailing and no refund of a lower fare difference. "
    "Drivers and other passengers travel free. Eligibility and asterisk meanings unknown."
)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).replace("<br>", " ").split())


def parse(page, selected, today):
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete page")
    empty_page.no_next_page(page)
    text = clean(page)
    required = ("Key dates 28 September 2026",
                "December 2026 – April 2027", "Visitor Regular fare only",
                "designated Saver travel times", "purchase at the ticket booth",
                "arrives at the ticket booth and not", "vehicle joins the queue",
                "no refund of any fare difference", "not for a specific departure time",
                "pedestrians) is complimentary")
    if not all(r in text for r in required):
        raise ValueError("Changed fare periods or conditions")
    if not "2026-09-28" <= today.isoformat() < "2027-05-01":
        raise ValueError("Outside verified table periods. Fares unknown.")
    tables = re.findall(r"<table>(.*?)</table>", page, re.S)
    if len(tables) != 3 or page.count("<table") != 3 or page.count("</table>") != 3:
        raise ValueError("Missing or additional fare tables")
    result = {}
    for table, (key, (name, count)) in zip(tables, TABLES.items()):
        rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
        if len(rows) != count + 1 or table.count("<tr") != len(rows) or table.count("</tr>") != len(rows):
            raise ValueError("Changed fare row count")
        headers = [clean(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)]
        if headers != [name, *COLUMNS]:
            raise ValueError("Changed vehicle heading, return fare basis or dates")
        entries = []
        seen = set()
        for row in rows[1:]:
            cells = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
            if len(cells) != 4 or row.count("<td") != 4 or "colspan" in row or "rowspan" in row:
                raise ValueError("Missing or changed price cells")
            label, *prices = cells
            if not label or label in seen or (key == "wide" and "wider than 3.0m" not in label):
                raise ValueError("Missing, duplicate or changed fare label")
            seen.add(label)
            pattern = "Free" if label == "All passengers including driver" else r"\$[1-9]\d*\.\d{2}"
            if not all(re.fullmatch(pattern, p) for p in prices):
                raise ValueError("Unknown return price")
            entries.append(dict(category=label, return_fares=dict(zip(COLUMNS, prices))))
        if key == "visitor" and "All passengers including driver" not in seen:
            raise ValueError("Missing passenger category")
        result[key] = entries
    return result[selected]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("table", choices=TABLES)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.islandconnections.com.au"}, timeout=14, max_bytes=500_000, same_page=True)
        now = datetime.now(timezone.utc)
        rows = parse(page, args.table, now.astimezone(ZoneInfo("Australia/Hobart")).date())
    except (ValueError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code, message = 6, f"Cannot verify Bruny Island fares: {exc}"
        if isinstance(exc, InputError):
            code, message = 2, str(exc)
        elif isinstance(exc, ZoneInfoNotFoundError):
            code, message = 3, "Missing Australia/Hobart time zone data"
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        payload = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    else:
        meta = provenance(URL, OWNER, retrieved_at=now.isoformat(), latest_data="2026-09-28")
        meta.update(total=len(rows), returned=len(rows), paging_complete=True, table=TABLES[args.table][0],
                    zone="Australia/Hobart", currency="AUD", conditions=CONDITIONS)
        payload = result_envelope(rows, meta)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | {URL} | fare structure from {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(CONDITIONS)
        print(f"All {len(rows)} rows, Australia/Hobart")
        print(meta["table"], *COLUMNS, sep=" | ")
        for row in rows:
            print(row["category"], *row["return_fares"].values(), sep=" | ")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
