#!/usr/bin/env python3
"""Read Aramex Australia's listed parcel delays by suburb, postcode or state."""
import unicodedata
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

OWNER = "Aramex Australia"
URL = "https://www.aramex.com.au/our-services/network-service-updates/"
HEADINGS = ["RF Code", "RF Name", "Suburb", "State", "Postcode", "Days Delayed", "Comment"]
STATES = ("ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA")
STATE_NAMES = {"australian capital territory": "ACT", "new south wales": "NSW",
               "northern territory": "NT", "queensland": "QLD", "south australia": "SA",
               "tasmania": "TAS", "victoria": "VIC", "western australia": "WA"}
NOTICE = ("Listed areas only. Update zone and type of day unspecified. "
          "Current conditions outside this snapshot are unknown. No parcel ETA.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.aramex.com.au"}, timeout=14, max_bytes=2_000_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected redirect away from the requested source")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def state_code(text):
    name = plain(text)
    return STATE_NAMES.get(name, name.upper())


def table_rows(source):
    if re.search(r"<t[dh]\b[^>]*\s(?:rowspan|colspan)\s*=", source, re.I):
        raise ValueError("Merged cells in delay table")
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", source, re.S)
    if not rows or len(rows) != source.count("<tr") or len(rows) != source.count("</tr>"):
        raise ValueError("No verifiable delay rows")
    rest = re.sub(r"<tr\b[^>]*>.*?</tr>", "", source, flags=re.S)
    if re.sub(r"</?(?:tbody|thead)\b[^>]*>", "", rest).strip():
        raise ValueError("Unexpected content in delay table")
    values = []
    # The published spreadsheet may include a named anchor in its first heading.
    rows[0] = rows[0].replace('<a name="RF Delays All!A1:G1"></a>', '', 1)
    for row in rows:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        if (len(cells) != 7 or any("<" in c for c in cells)
                or re.sub(r"<td\b[^>]*>.*?</td>", "", row, flags=re.S).strip()):
            # Keep malformed rows for comparison with the second copy. Never shift columns.
            values.append(row)
        else:
            values.append([" ".join(html.unescape(c).split()) for c in cells])
    if values[0] != HEADINGS:
        raise ValueError("Changed column order")
    return values[1:]


def parse(page, now, skipped=None):
    page = visible_html(page, retain_hidden=r'^<div id="panel-nodelays" style="display:none">$')
    if "</html>" not in page or re.search(
            r"""\bhref\s*=\s*["']?[^"'<>#\s]*(?:\?|&(?:amp;)?)page=\d+|"""
            r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=["'\s/>])""", page, re.I):
        raise ValueError("Incomplete or paged update")
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    stamp, = re.findall(r'<div id="lastUpdated">\s*Updated on ([^<]+?)\s*</div>', page)
    # Aramex also prints a 24-hour time with a redundant AM or PM suffix.
    clock = "%H:%M PM" if re.search(r" (?:1[3-9]|2[0-3]):[0-5]\d PM$", stamp) else "%I:%M %p"
    if re.search(r" 00:[0-5]\d AM$", stamp):
        clock = "%H:%M AM"
    updated = datetime.strptime(stamp, "%d/%m/%Y " + clock)
    # The source supplies no offset. Bound the date without inventing a timezone.
    if updated.date() > (now + timedelta(hours=14)).date():
        raise ValueError(f"Future network update ({stamp}). Current delays unknown.")
    first, second = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    visible = visible_html(page)
    if first not in re.findall(r"<table\b[^>]*>(.*?)</table>", visible, re.S):
        raise ValueError("Missing visible delay table")
    rows = table_rows(first)
    if rows != table_rows(second) or page.count('id="mainContent"') != 1 or page.count("<table") != 2:
        raise ValueError("Inconsistent copies of the delay table")
    records, groups = [], {}
    for index, values in enumerate(rows, 1):
        if isinstance(values, str):
            label = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", values)).split())[:100]
            if skipped is not None:
                skipped.append(f"row {index} ({label or 'missing columns'})")
            continue
        code, region, suburb, state, postcode, days, comment = values
        if (state not in STATES or not re.fullmatch(r"[0-9]{4}", postcode)
                or not re.fullmatch(r"[0-9]+", days) or not code or not region or not suburb
                or any(not v.isprintable() or "\ufffd" in v for v in (code, region, suburb, comment))):
            if skipped is not None:
                skipped.append(f"row {index} ({suburb} {postcode})")
            continue
        record = dict(rf_code=code, rf_name=region, suburb=suburb, state=state, postcode=postcode,
                      days_delayed=int(days), comment=comment or None)
        groups.setdefault((plain(suburb), state, postcode), []).append(record)
        records.append(record)
    if not rows and page.count('<div id="panel-nodelays">') != 1:
        raise ValueError("Cannot verify the empty delay table")
    if rows and not records:
        raise ValueError("No readable delay rows")
    for group in groups.values():
        conflict = len({r["days_delayed"] for r in group}) > 1
        for row in group:
            row["conflicting_days"] = conflict
    return stamp, updated.date().isoformat(), records


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--postcode", help="four digits including leading zeroes")
    parser.add_argument("--suburb", help="exact suburb, case-insensitive")
    parser.add_argument("--state", type=state_code, choices=STATES, help="state or territory name or abbreviation")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.postcode is not None and not re.fullmatch(r"[0-9]{4}", args.postcode):
        raise InputError("Supply four postcode digits")
    suburb = plain(args.suburb)
    if args.suburb is not None and not suburb:
        raise InputError("Supply a non-empty suburb")
    page = fetch_text(URL)
    now = datetime.now(timezone.utc)
    skipped = []
    stamp, day, records = parse(page, now, skipped)
    rows = [r for r in records if (not args.postcode or r["postcode"] == args.postcode)
            and (not args.state or r["state"] == args.state) and (not suburb or plain(r["suburb"]) == suburb)]
    if not rows and skipped:
        raise ValueError(f"No verified match. Skipped {len(skipped)}: " + ", ".join(skipped))
    if records and not rows:
        raise InputError(f"No matching delay listed in the {stamp} update. Delivery status unknown.")
    warning = NOTICE
    if not records:
        warning += " No delays listed. Delivery status unknown."
    if (now.date() - datetime.fromisoformat(day).date()).days > 7:
        warning += " Stale update over seven days old. Current delays unknown."
    if skipped:
        warning += f" Skipped {len(skipped)} invalid entries: " + ", ".join(skipped)
    if any(r["conflicting_days"] for r in rows):
        warning += " Conflicting days listed for the same locality. Report all values."
    meta = provenance(URL, OWNER, latest_data=day, retrieved_at=now.isoformat())
    meta.update(total=len(rows), returned=len(rows), listed_rows=len(records) + len(skipped),
                paging_complete=True, updated_as_printed=stamp, warning=warning,
                skipped_count=len(skipped), skipped=skipped)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        payload = run(argv)
    except (ValueError, nzfetch.FetchError) as exc:
        code, message = 6, f"Cannot verify network update: {exc}"
        if isinstance(exc, InputError):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        payload = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{OWNER} | {URL} | updated {meta['updated_as_printed']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['total']} matching rows of {meta['listed_rows']}, unpaged. {meta['warning']}")
        for row in payload["results"]:
            print(row["suburb"], row["state"], row["postcode"], "|", row["rf_code"], row["rf_name"],
                  "| days delayed", row["days_delayed"], "(conflict)" if row["conflicting_days"] else "",
                  "|", row["comment"] or "no comment")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
