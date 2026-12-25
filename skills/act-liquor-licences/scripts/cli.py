#!/usr/bin/env python3
"""Read ACT liquor licence entries by venue, suburb or number."""
import html
import unicodedata
import argparse
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import time

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.data.act.gov.au"
BASE = f"https://{HOST}/resource/i6ry-8hhd.json"
FIELDS = ("licencenumber", "licencecode", "licencetype", "tradingnames", "dateexpiry", "dateissued",
          "suburb", "state", "postcode")
URL = BASE + f"?$select={','.join(FIELDS)},:id,:updated_at&$limit=2001&$order=licencenumber,:id"
TOTALS = BASE + "?$select=count(*),count(suburb),count(state),count(postcode),max(:updated_at)"
OWNER = "ACT Government, City and Environment"
LICENCE = "CC BY 4.0"
NOTICE = ("Rows can share a number and include past expiry dates. Current authority unknown. "
          "Missing localities cannot match suburb searches.")
NUMBER = r"[0-9]{8}(?:[0-9]{3})?"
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
    return empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000, same_page=True))


def parse(data, total, now):
    if not isinstance(data, list) or len(data) > 2000 or len(data) != int(total["count"]):
        raise ValueError("Missing or incomplete licence snapshot")
    for key in ("suburb", "state", "postcode"):
        if sum(item.get(key) is not None for item in data) != int(total[f"count_{key}"]):
            raise ValueError(f"Inconsistent {key} count")
    if not data and total.get("max_updated_at") is None:
        return []
    updated = datetime.fromisoformat(total["max_updated_at"].replace("Z", "+00:00"))
    if updated - now > timedelta(minutes=5):
        raise ValueError("Future snapshot update")
    ids, stamps, rows = set(), set(), []
    for item in data:
        identity = item[":id"]
        if not isinstance(identity, str) or not identity.strip() or identity in ids:
            raise ValueError("Missing or repeated portal ID")
        ids.add(identity)
        stamp = datetime.fromisoformat(item[":updated_at"].replace("Z", "+00:00"))
        if stamp.tzinfo is None or stamp > updated:
            raise ValueError("Row time disagrees with snapshot date")
        stamps.add(stamp)
        row = {k: item.get(k) for k in FIELDS}
        for key, value in row.items():
            if key in ("suburb", "state", "postcode") and value is None:
                continue
            if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
                raise ValueError(f"Missing or invalid {key}")
        if not re.fullmatch(NUMBER, row["licencenumber"]):
            raise ValueError("Unexpected licence number")
        if row["postcode"] and not re.fullmatch(r"[0-9]{4}", row["postcode"]):
            raise ValueError("Unexpected postcode")
        issued, expiry = [datetime.strptime(row[k], "%Y-%m-%dT00:00:00.000").date()
                          for k in ("dateissued", "dateexpiry")]
        if expiry < issued:
            raise ValueError("Expiry before issue")
        row.update(dateissued=issued.isoformat(), dateexpiry=expiry.isoformat(),
                   past_expiry_date=expiry < now.date())
        rows.append(row)
    if updated not in stamps:
        raise ValueError("Inconsistent register update")
    return rows


def folded(value):
    return plain(value)


def lookup(args, meta):
    term = args.licence.strip().casefold() if args.licence else folded(args.name or args.suburb)
    if not term or (args.licence and not re.fullmatch(NUMBER, term)):
        raise InputError("Supply a trading name, suburb or 8 or 11 digit licence number")
    total, = fetch(TOTALS)
    time.sleep(1)
    data = fetch(URL)
    now = datetime.now(ZoneInfo("Australia/Sydney"))
    rows = parse(data, total, now)
    stamp = total.get("max_updated_at")
    if stamp and now - datetime.fromisoformat(stamp.replace("Z", "+00:00")) > timedelta(hours=72):
        meta["notice"] = "Snapshot over 72 hours old. " + meta["notice"]
    if args.name:
        matches = [r for r in rows if term in folded(r["tradingnames"])]
    elif args.suburb:
        matches = [r for r in rows if term == folded(r["suburb"])]
    else:
        matches = [r for r in rows if term == r["licencenumber"]]
    meta.update(retrieved_at=now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                latest_data=stamp, register_total=len(rows), matched=len(matches),
                unique_numbers=len({r["licencenumber"] for r in matches}),
                missing_suburbs=sum(r["suburb"] is None for r in rows),
                paging_complete=True, timezone="Australia/Sydney", local_date=now.date().isoformat())
    if not rows:
        meta["notice"] += " No licences listed. Current authority is unknown."
    elif not matches:
        raise InputError("No matching rows in this snapshot. Some locality fields are missing.")
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--name", help="part of a published trading name")
    group.add_argument("--licence", help="exact licence number")
    group.add_argument("--suburb", help="exact published suburb")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    meta.update(notice=NOTICE, count_url=TOTALS)
    try:
        payload = lookup(parser.parse_args(argv), meta)
    except ZoneInfoNotFoundError:
        payload = error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, OverflowError) as exc:
        payload = error_envelope(6, f"Cannot verify register snapshot: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(f"{OWNER} · {LICENCE}\n{URL}\nSnapshot {meta['latest_data']} · retrieved {meta['retrieved_at']}")
        print(f"{meta['matched']} of {meta['register_total']} entries · {meta['notice']}")
        print(f"{meta['unique_numbers']} matching numbers | {meta['missing_suburbs']} register rows lack suburb")
        for row in payload["results"]:
            place = " · ".join(row[k] or "unknown" for k in ("suburb", "state", "postcode"))
            print(f"{row['tradingnames']} · {place}")
            print(f"{row['licencenumber']} · {row['licencetype']} ({row['licencecode']})")
            warning = " · past listed expiry" if row["past_expiry_date"] else ""
            print(f"Issued {row['dateissued']} · expiry {row['dateexpiry']} ACT{warning}")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
