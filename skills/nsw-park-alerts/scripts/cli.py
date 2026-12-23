#!/usr/bin/env python3
"""Search NSW National Parks alert location text, for personal non-commercial use."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "NSW National Parks and Wildlife Service"
PAGE = "https://www.nationalparks.nsw.gov.au/alerts/alerts-list"
HOST = "api-prd.nswparks.cloud"
TERMS = "Personal non-commercial use only. CC BY 4.0 with exceptions. © State of NSW and DCCEEW."
SCOPE = ("Text matches in published locations only. Includes upcoming and partial closures. "
         "Check full notices for exceptions. Current conditions and feed freshness unknown.")
FIELDS = "AlertId Type Title AlertStatus LastModifiedDate LocationDetail AlertTimeText".split()


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def parse(data, today):
    if any(data.get(k) for k in ("next", "nextPage", "hasMore", "NextPage")):
        raise ValueError("Unexpected pagination")
    counts = {}
    for entry in data["AlertsMeta"]["AlertTypes"]:
        name, count = entry["Name"], entry["Count"]
        if not isinstance(name, str) or name in counts or type(count) is not int or count < 0:
            raise ValueError("Invalid type counts")
        counts[name] = count
    alerts = data["Alerts"]
    if not isinstance(alerts, list) or not alerts or Counter(r["Type"] for r in alerts) != Counter(counts):
        raise ValueError("Empty feed or alert totals disagree")
    seen = set()
    rows = []
    for alert in alerts:
        row = {key: alert[key] for key in FIELDS}
        if not all(isinstance(s, str) and s.strip() for s in row.values()):
            raise ValueError("Missing alert fields")
        if row["AlertId"] in seen or row["AlertStatus"] not in ("Active", "Upcoming"):
            raise ValueError("Duplicate ID or unknown alert status")
        seen.add(row["AlertId"])
        if type(alert["IsEmergency"]) is not bool or not isinstance(alert["DelayedSignageText"], str):
            raise ValueError("Missing signage or emergency flag")
        row.update(IsEmergency=alert["IsEmergency"], DelayedSignageText=alert["DelayedSignageText"])
        # Some records have 7 fractional digits, unsupported by Python 3.10.
        if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?", row["LastModifiedDate"]):
            raise ValueError("Invalid modification time")
        datetime.fromisoformat(row["LastModifiedDate"][:19])
        rows.append(row)
    rows.sort(key=lambda r: r["LastModifiedDate"], reverse=True)
    latest = rows[0]["LastModifiedDate"]
    age = today - datetime.fromisoformat(latest[:19]).date()
    if not -1 <= age.days <= 1:
        raise ValueError("Most recent modification date outside one day of UTC date")
    return rows, latest


def normal(text):
    return " ".join(text.casefold().replace("’", "'").split())


def lookup(args, meta):
    page = nzfetch.fetch_text(PAGE, timeout=10, allowed_hosts={"www.nationalparks.nsw.gov.au"})
    links = re.findall(r'data-alerts-url="([^"]+)"', page)
    if len(links) != 1 or not re.fullmatch(
            r"https://api-prd\.nswparks\.cloud/api/v1/AlertsClosures/alerts/[a-fA-F0-9-]{36}", links[0]):
        raise ValueError("Missing public alerts link on NSW Parks page")
    meta["source_url"] = links[0]
    data = nzfetch.fetch_json(links[0], timeout=15, max_bytes=16_000_000, allowed_hosts={HOST})
    meta.update(provenance(links[0], OWNER, licence=TERMS), alerts_page=PAGE)
    rows, latest = parse(data, datetime.now(timezone.utc).date())
    matches = []
    for row in rows:
        visible = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", row["LocationDetail"])
        if args.place and normal(args.place) not in normal(visible):
            continue
        if args.kind and normal(args.kind) != normal(row["Type"]):
            continue
        matches.append(row)
    meta.update(latest_data=latest, feed_count=len(rows), total_matches=len(matches),
                truncated=len(matches) > args.limit, returned=min(args.limit, len(matches)),
                paging_complete=True, scope=SCOPE,
                times="NPWS clock text as displayed. LastModifiedDate has no offset. Retrieval is UTC.")
    if not matches:
        raise InputError("No matching location text or alert type in this snapshot. Conditions unknown.")
    return result_envelope(matches[:args.limit], meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--place", help="substring of published location text")
    parser.add_argument("--kind", help="full alert type, for example Closure or NPWS fire ban")
    parser.add_argument("--limit", type=int, default=5, help="1–100 most recently modified matches")
    parser.add_argument("--json", action="store_true")
    meta = provenance(PAGE, OWNER)
    try:
        args = parser.parse_args(argv)
        if any(s is not None and not s.strip() for s in (args.kind, args.place)) or not 1 <= args.limit <= 100:
            raise InputError("Use nonblank filters and a limit of 1–100")
        data = lookup(args, meta)
    except InputError as exc:
        data = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        data = error_envelope(code, f"source request failed: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        data = error_envelope(6, f"Unusable alert feed. {exc}", meta)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, TERMS, PAGE)
        print(f"Latest edit {meta['latest_data']} · retrieved {meta['retrieved_at']} · {meta['times']}")
        print(f"{meta['returned']} of {meta['total_matches']} matches in one snapshot. {SCOPE}")
        for row in data["results"]:
            print(row["Type"], row["AlertStatus"], row["Title"], row["LastModifiedDate"], sep=" · ")
            print(row["LocationDetail"], row["AlertTimeText"], sep="\n")
            if row["IsEmergency"] or row["DelayedSignageText"]:
                print("Emergency flag", row["IsEmergency"], row["DelayedSignageText"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
