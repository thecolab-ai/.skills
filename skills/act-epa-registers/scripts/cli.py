#!/usr/bin/env python3
"""Read one ACT EPA register, preserving each published row and date."""
import html
import re
import unicodedata
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.data.act.gov.au"
OWNER = "Access Canberra"
AUTH = "authorisations"
AGREE = "agreements"
URLS = {AUTH: f"https://{HOST}/resource/yntp-rvcu.json", AGREE: f"https://{HOST}/resource/pxch-cjvc.json"}
LICENCES = {AUTH: "CC BY-SA 4.0", AGREE: "CC BY 4.0"}
FIELDS = {AUTH: "activity,authorisationno,status,partyname,date,ceaseexpirydate,suburb",
          AGREE: "agreementnumber,partyname,agreementtype,dateentered,dateagreementceases,status"}
NOTICE = ("Snapshot only. Status labels may conflict with dates. Current legal status unknown. "
          "Counts include repeated register numbers and repeated details.")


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


def fetch(url):
    return empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=2000000, same_page=True))


def folded(value):
    return " ".join((value or "").split()).casefold()


def parse(data, summary, kind, now):
    if (not isinstance(data, list) or len(data) > 2500
            or int(summary["count"]) != len(data)):
        raise ValueError("Incomplete register")
    stamp = summary.get("max_updated_at")
    if not data and stamp is None:
        return [], None
    updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if updated.tzinfo is None or updated > now:
        raise ValueError("Unverifiable register timestamp")
    seen = set()
    rows = []
    for item in data:
        if item[":updated_at"] != stamp or not item[":id"].strip() or item[":id"] in seen:
            raise ValueError("Mixed updates or repeated source row ID")
        seen.add(item[":id"])
        if kind == AUTH:
            number, activity = item["authorisationno"], item["activity"]
            start, end = item["date"], item.get("ceaseexpirydate")
            pattern = "%Y-%m-%dT00:00:00.000"
        else:
            number, activity = item["agreementnumber"], item["agreementtype"]
            start, end = item["dateentered"], item.get("dateagreementceases")
            pattern = "%Y-%m-%d"
        label, party = item["status"], item["partyname"]
        if not all(v.strip() for v in (number, activity, label, party)):
            raise ValueError("Missing number, activity, status or party")
        start = datetime.strptime(start, pattern).date()
        end = datetime.strptime(end, pattern).date() if end is not None else None
        past = end < now.date() if end else None
        warnings = []
        if label not in ("Current", "Ceased", "Expired", "Cancelled", "Suspended"):
            warnings.append("Unclear status text. Meaning unknown.")
        if label == "Current" and past:
            warnings.append("Marked Current with an elapsed end date.")
        if end and end < start:
            warnings.append("End date precedes register date.")
        row = dict(number=number, party=party, activity=activity, status_text=label,
                   register_date=start.isoformat(), end_date=end.isoformat() if end else None,
                   past_end_date=past, warnings=warnings)
        if kind == AUTH:
            row["suburb"] = item["suburb"].strip() or None
        rows.append(row)
    if not any(r["end_date"] for r in rows):
        raise ValueError("Missing end dates across the register")
    return rows, updated


def lookup(args, meta):
    kind = args.register
    url = URLS[kind]
    meta.update(provenance(url, OWNER, licence=LICENCES[kind]), register=kind)
    term = folded(args.number) if args.number else plain(args.party or args.activity or args.suburb)
    if not term or (args.suburb and kind != AUTH):
        raise InputError("Supply a nonblank search. Suburb applies only to authorisations.")
    summary, = fetch(url + "?$select=count(*),max(:updated_at)")
    time.sleep(1)
    data = fetch(url + f"?$select={FIELDS[kind]},:updated_at,:id&$limit=2501")
    now = datetime.now(ZoneInfo("Australia/Sydney"))
    rows, stamp = parse(data, summary, kind, now)
    matches = []
    for row in rows:
        if args.number and folded(row["number"]) != term:
            continue
        if args.party and term not in plain(row["party"]):
            continue
        if args.activity and term not in plain(row["activity"]):
            continue
        if args.suburb and term != plain(row["suburb"]):
            continue
        matches.append(row)
    stale = stamp is not None and (now - stamp).days > 45
    meta.update(retrieved_at=now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                source_updated=summary.get("max_updated_at"), timezone=now.tzinfo.key,
                local_date=now.date().isoformat(), total=len(rows), matched=len(matches),
                paging_complete=True, stale=stale, notice=("Over 45 days old. " if stale else "") + NOTICE)
    if kind == AUTH:
        meta["missing_suburb"] = sum(r["suburb"] is None for r in rows)
    if not rows:
        meta["notice"] += " No entries listed. Current legal status is unknown."
    elif not matches:
        raise InputError("No matching rows in this snapshot. Some authorisations lack suburbs.")
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("register", choices=URLS)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--number", help="exact register number including leading zeros")
    group.add_argument("--party", help="party name fragment")
    group.add_argument("--activity", help="activity or agreement type fragment")
    group.add_argument("--suburb", help="exact authorisation suburb")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URLS[AGREE] if AGREE in argv else URLS[AUTH], OWNER)
    try:
        payload = lookup(parser.parse_args(argv), meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        payload = error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        payload = error_envelope(6, f"Cannot verify EPA register: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print(meta["notice"])
        print(OWNER, meta["licence"], meta["source_url"])
        print("Updated", meta["source_updated"], "retrieved", meta["retrieved_at"])
        print(f"{meta['matched']}/{meta['total']} rows in {meta['register']}")
        if "missing_suburb" in meta:
            print(meta["missing_suburb"], "rows lack suburb")
        for r in payload["results"]:
            print(r["number"], r["party"], "|", r["activity"])
            if "suburb" in r:
                print("Suburb", r["suburb"] or "unknown")
            print("Status text", r["status_text"], "| ACT date", r["register_date"],
                  "| end", r["end_date"] or "unknown")
            for warning in r["warnings"]:
                print(warning)
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
