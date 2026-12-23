#!/usr/bin/env python3
"""Look up postcode records in Matthew Proctor's Australian community directory."""
import argparse
import csv
import io
import json
import re
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Matthew Proctor"
SITE = "https://www.matthewproctor.com"
PAGE = SITE + "/australian_postcodes"
URL = SITE + "/Content/postcodes/australian_postcodes.csv"
RIGHTS = "© Matthew Proctor. Free download. No explicit open licence found."
STATES = ("ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA")
NOTICE = ("Community snapshot only. Currency unknown. Individual entries may be old or incomplete. "
          "Does not verify Australia Post delivery or address validity.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def directory(page, today):
    dates = re.findall(r'"dateModified"\s*:\s*"([^"]+)"', page)
    totals = re.findall(r"database currently contains <b>([0-9,]+)</b> entries", page)
    states = re.findall(r"<td>([A-Z]{2,3})</td>\s*<td>[^<]+</td>\s*<td>([0-9,]+)</td>", page)
    if (len(dates) != 1 or len(totals) != 1 or len(states) != len(STATES) or "</html>" not in page
            or 'href="Content/postcodes/australian_postcodes.csv"' not in page):
        raise ValueError("Missing or changed directory metadata")
    stamp = date.fromisoformat(dates[0])
    counts = {state: int(count.replace(",", "")) for state, count in states}
    if (set(counts) != set(STATES) or min(counts.values()) <= 0
            or sum(counts.values()) != int(totals[0].replace(",", ""))):
        raise ValueError("Directory state totals disagree")
    if not timedelta(days=-1) <= today - stamp <= timedelta(days=366):
        raise ValueError("Directory update date too old or in future")
    return stamp, counts


def parse(text, counts, postcode, locality, state):
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff"), newline=""), strict=True)
    fields = reader.fieldnames or []
    if (len(set(fields)) != len(fields) or "\ufffd" in text
            or not {"id", "postcode", "locality", "state", "type", "status"} <= set(fields)):
        raise ValueError("Postcode CSV header or encoding changed")
    seen, totals, rows = set(), Counter(), []
    excluded = 0
    for item in reader:
        if None in item or None in item.values():
            raise ValueError("Truncated or malformed postcode row")
        key, code, name = item["id"], item["postcode"], item["locality"].strip()
        region, kind, note = item["state"], item["type"], item["status"]
        if (key in seen or not key.isdecimal() or not re.fullmatch("[0-9]{4}", code)
                or not name or not name.isprintable() or region not in STATES
                or kind not in ("", "Delivery Area", "LVR", "Post Office Boxes")
                or (note and not re.fullmatch(r"(?:Updated|Added|Removed) [0-9]{1,2}-[A-Za-z]+-[0-9]{4}(?: SA3| AUSPOST)?", note))):
            raise ValueError("Unexpected postcode, locality, type, status or duplicate ID")
        totals[region] += 1
        seen.add(key)
        if note.startswith("Removed "):
            excluded += 1
            continue
        if state and region != state or postcode and code != postcode or locality and name.casefold() != locality:
            continue
        rows.append(dict(record_id=key, postcode=code, locality=name, state=region,
                         postcode_type=kind or None, record_note=note or None))
    if totals != counts:
        raise ValueError("CSV incomplete or different from directory totals")
    return rows, excluded


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    query = parser.add_mutually_exclusive_group(required=True)
    query.add_argument("--postcode", help="four digits, preserving leading zeros")
    query.add_argument("--locality", help="exact suburb or locality name, ignoring case")
    parser.add_argument("--state", choices=STATES, type=str.upper, help="state or territory abbreviation")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    try:
        args = parser.parse_args(argv)
        if args.postcode is not None and not re.fullmatch("[0-9]{4}", args.postcode):
            raise InputError("Supply all four postcode digits")
        name = args.locality.strip().casefold() if args.locality is not None else None
        if name == "":
            raise InputError("Supply a locality")
        options = dict(allowed_hosts={"www.matthewproctor.com"}, timeout=20)
        page = nzfetch.fetch_text(PAGE, max_bytes=500_000, **options)
        stamp, counts = directory(page, datetime.now(timezone.utc).date())
        text = nzfetch.fetch_text(URL, max_bytes=12_000_000, **options)
        rows, excluded = parse(text, counts, args.postcode, name, args.state)
        if not rows:
            raise InputError("No matching entry after excluding removed rows. Postcode unknown.")
        meta = provenance(URL, OWNER, licence=RIGHTS, latest_data=stamp.isoformat())
        meta.update(directory_url=PAGE, directory_rows=sum(counts.values()), removed_rows=excluded,
                    total=len(rows), returned=len(rows), paging_complete=True, notice=NOTICE)
        return result_envelope(rows, meta)
    except (ValueError, csv.Error, nzfetch.FetchError) as exc:
        code, message = 6, f"Unexpected directory data: {exc}"
        if isinstance(exc, InputError):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        return error_envelope(code, message, provenance(PAGE, OWNER, licence=RIGHTS),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    payload = lookup(argv)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{OWNER} | {URL} | directory dated {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['total']} matching records. {NOTICE}")
        for row in payload["results"]:
            print(row["postcode"], row["locality"], row["state"], row["postcode_type"] or "type unknown",
                  row["record_note"] or "no update note", sep=" | ")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
