#!/usr/bin/env python3
"""Read Sendle Australia's estimated transit times or default Sydney rate card."""
import argparse
from datetime import datetime, timedelta, timezone
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Sendle"
URL = "https://www.sendle.com/domestic"
INTERNATIONAL = "https://www.sendle.com/international-delivery"
TIER = "Showing rates for Tier 4 $1,000+ per month"
HEADERS = {
    "domestic": ["Shipping Service", "Same city (Metro)", "Interstate (Metro)", "Regional", "Remote"],
    "international": ["Shipping Service", "New Zealand", "Asia", "United States", "Canada",
                      "United Kingdom", "EU", "Rest of World"],
    "rates": [TIER, "Same city", "National", "Regional", "Remote"],
}
SIZES = ["250g", "500g", "1kg", "3kg", "5kg", "10kg", "20kg", "25kg"]
PRICING = ("Sendle Standard from Sydney. Tier 4 ($1,000+ per month). Australian dollars assumed. "
           "GST and fuel surcharge included. 'from' means a column minimum. "
           "Cache time only, effective dates and current quotes unknown.")
TIMES = ("Estimated business days from pickup. Publication date and current delivery times unknown. "
         "Regional or remote delivery and customs can take longer. No guarantee.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


class TableVisibility(HTMLParser):
    """Reject explicit withdrawal markers before flattening the table to text."""

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()
        style = re.sub(r"\s+", "", attributes.get("style") or "").lower()
        if (tag in {"del", "s", "strike", "template", "script", "style"} or "hidden" in attributes
                or (tag != "svg" and (attributes.get("aria-hidden") or "").lower() == "true")
                or {"hidden", "invisible", "line-through"}.intersection(classes)
                or any(rule in style for rule in ("display:none", "visibility:hidden", "line-through"))):
            raise ValueError("Hidden or withdrawn table content")


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def price_stamp(page, now):
    if (not re.search(r'<button [^>]*aria-checked="true"[^>]*>Incl GST</button>', page)
            or "Viewing domestic rates from Sydney" not in clean(page)):
        raise ValueError("Unverified GST or origin")
    state = re.search(
        r'needsRefresh:(![01]),rows:[^<]*?dataUpdatedAt:([0-9]{13}),error:null,'
        r'[^<]*?isInvalidated:!1,status:"success"[^<]*?liveRates:getLiveTable"'
        r'[^<]*?tierCode:"TIER_4",originZones:[^<]*?\["sydney"\][^<]*?service:"standard"', page)
    if not state or page.count("needsRefresh:") != 1:
        raise ValueError("Cannot verify Sydney Standard Tier 4 rate cache state")
    refresh, stamp = state.groups()
    cached = datetime.fromtimestamp(int(stamp) / 1000, timezone.utc)
    if not -timedelta(minutes=5) <= now - cached <= timedelta(days=1):
        raise ValueError("Stale or future rate cache. Prices unknown.")
    return cached.isoformat(), refresh == "!0"


def parse(page, mode, now):
    if ("</html>" not in page or "\ufffd" in page or re.search(r"""rel=['"]next""", page, re.I)):
        raise ValueError("Incomplete or paginated response")
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    tables = re.findall(r'(<table\b[^>]*>.*?</table>)</div><p [^>]*>(.*?)</p>', page, re.S)
    count = 1 if mode == "international" else 2
    if len(tables) != count or page.count("<table") != count:
        raise ValueError("Changed table count")
    rates = mode == "rates"
    table, footer = tables[-1 if rates else 0]
    visibility = TableVisibility()
    visibility.feed(table + footer)
    visibility.close()
    headers = [clean(cell) for cell in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    if headers != HEADERS[mode]:
        raise ValueError("Changed destination, tier or service headings")
    note = clean(footer)
    stamp = needs_refresh = None
    if rates:
        if not all(s in note for s in ("Sendle Standard for parcels sent from Sydney",
                                       "Price includes fuel surcharge", 'A "from" price is the lowest')):
            raise ValueError("Rate conditions changed")
        stamp, needs_refresh = price_stamp(page, now)
    elif "business days" not in note or "pickup" not in note:
        raise ValueError("Changed transit time basis")
    expected = SIZES if rates else ["Sendle Standard", "Sendle Courier Express" if count == 1 else "Sendle Express"]
    header, *body = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if len(body) != len(expected) or table.count("<tr") != len(body) + 1 or "<td" in header:
        raise ValueError("Incomplete table")
    rows = []
    for row, label in zip(body, expected):
        cells = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) != len(headers) or row.count("<td") != len(cells):
            raise ValueError("Incomplete row")
        if rates:
            if not re.fullmatch(r"[A-Za-z-]+ " + label + r" & [1-9]\d*L", cells[0]):
                raise ValueError("Changed package size")
            for column, value in enumerate(cells[1:]):
                prefix = "from " if column else ""
                if not re.fullmatch(prefix + r"\$[1-9]\d*\.\d{2}", value):
                    raise ValueError("Changed price or minimum label")
        else:
            if cells[0] != label:
                raise ValueError("Changed shipping service")
            for value in cells[1:]:
                match = re.fullmatch(r"([1-9]\d*)[-–]([1-9]\d*) (?:business )?days", value)
                if not match or int(match[1]) > int(match[2]):
                    raise ValueError("Unexpected transit range")
        rows.append(dict(label=cells[0], destinations=dict(zip(headers[1:], cells[1:]))))
    return rows, stamp, note, needs_refresh


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("table", choices=HEADERS)
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.table == "international":
            url = INTERNATIONAL
        page = nzfetch.fetch_text(url, allowed_hosts={"www.sendle.com"}, timeout=14, max_bytes=1_000_000)
        now = datetime.now(timezone.utc)
        rows, stamp, note, needs_refresh = parse(page, args.table, now)
    except (ValueError, nzfetch.FetchError) as exc:
        code, message = 6, f"Cannot verify Sendle table: {exc}"
        if isinstance(exc, InputError):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        payload = error_envelope(code, message, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
    else:
        meta = provenance(url, OWNER, retrieved_at=now.isoformat(), latest_data=stamp)
        meta.update(total=len(rows), returned=len(rows), paging_complete=True, table=args.table,
                    source_note=note, warning=PRICING if stamp else TIMES)
        if stamp:
            meta["needs_refresh"] = needs_refresh
            if needs_refresh:
                meta["warning"] += " Sendle flags these cached prices for refresh. They may change after page load."
        payload = result_envelope(rows, meta)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print(f"Sendle Australia | {url} | retrieved {meta['retrieved_at']} | all {len(rows)} rows")
        if stamp:
            print("Rate cache", stamp)
        print(meta["warning"], note, sep="\n")
        for r in rows:
            print(r["label"], *(f"{k} {v}" for k, v in r["destinations"].items()), sep=" | ")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
