#!/usr/bin/env python3
"""Read the planned works shown by Power and Water Corporation, NT."""
from __future__ import annotations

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

URL = "https://www.powerwater.com.au/customers/outages"
PUBLISHER = "Power and Water Corporation"
TERMS = "Private use only. See https://www.powerwater.com.au/disclaimer"
DARWIN = timezone(timedelta(hours=9, minutes=30))
NOTE = ("Planned work only. Scheduled times do not confirm a loss or restoration of supply. "
        "Updates run 6am–10pm ACST. Last update time unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def local_time(value: str) -> datetime:
    if re.fullmatch(r"\d{10}|\d{13}", value):
        return datetime.fromtimestamp(int(value) / (1000 if len(value) == 13 else 1), DARWIN)
    if not re.fullmatch(r"\d{4}-\d\d-\d\d[ T]\d\d:\d\d(?::\d\d)?", value):
        raise ValueError("missing or changed outage timestamp")
    return datetime.fromisoformat(value).replace(tzinfo=DARWIN)


def field(card: str, name: str, optional=False) -> str | None:
    # Formatted street lists and service notices are entity-encoded HTML.
    matches = re.findall(r'<(?:span|div) class="(?:[^"]* )?outage-' + name +
                         r'"[^>]*>(.*?)</(?:span|div)>', card, re.S)
    if not matches and optional:
        return None
    if len(matches) != 1:
        raise ValueError(f"missing or repeated outage field {name}")
    markup = html.unescape(matches[0])
    markup = re.sub(r"<(?:br\b[^>]*|/li|/p|/div)>", "\n", markup, flags=re.I)
    lines = html.unescape(re.sub(r"<[^>]+>", " ", markup)).splitlines()
    text = "\n".join(" ".join(line.split()) for line in lines if line.strip())
    if not text and not optional:
        raise ValueError(f"empty outage field {name}")
    return text or None


def schedule(page: str, now: datetime) -> list[dict]:
    # The storefront-style tabs are populated locally from one list. The raw
    # list also contains old, resolved and not-yet-displayed entries.
    if not re.search(r"\bUPCOMING_DAYS\s*=\s*14\s*;", page) or "</html>" not in page:
        raise ValueError("truncated listing or changed 14-day window")
    listing = re.search(r'<ul id="outageList"[^>]*>(.*?)</ul>', page, re.S)
    if not listing:
        raise ValueError("missing outage list")
    body = re.sub(r"<!--.*?-->", "", listing[1], flags=re.S)
    pattern = r'<li class="outage-item">\s*<article class="card">(.*?)</article>\s*</li>'
    cards = re.findall(pattern, body, re.S)
    if not cards or re.sub(pattern, "", body, flags=re.S).strip() or len(cards) != page.count('<li class="outage-item">'):
        raise ValueError("empty, changed or incomplete outage cards")
    rows = []
    for card in cards:
        kind = field(card, "type").casefold()
        state = field(card, "resolved").casefold()
        if kind in ("unplanned", "unplanned outage") or state in ("resolved", "restored", "complete", "completed"):
            continue
        if kind not in ("planned", "planned works") or state not in ("unresolved", "not resolved", "in progress", "ongoing"):
            raise ValueError("unknown outage type or resolution state")
        start = local_time(field(card, "start-sort"))
        end = local_time(field(card, "end-sort"))
        if end <= start:
            raise ValueError("invalid planned work interval")
        if end < now or start > now + timedelta(days=14):
            continue
        region = field(card, "region")
        region = {"AliceSprings": "Alice Springs and Central Desert", "DarwinRural": "Darwin Rural"}.get(region, region)
        rows.append({
            "service": field(card, "supply-type"),
            "region": region,
            "suburbs": " ".join(field(card, "suburbs").split()),
            "window": "in progress" if start <= now else "scheduled",
            "starts_at": start.isoformat(),
            "scheduled_end": end.isoformat(),
            "impact": field(card, "planned-details", optional=True),
            "streets": field(card, "streets", optional=True),
            "work_order": field(card, "work-order-number", optional=True),
        })
    if not rows:
        raise ValueError("no current or upcoming planned works found, listing may be stale")
    return sorted(rows, key=lambda row: row["starts_at"])


def lookup(args) -> dict:
    if args.place is not None and not args.place.strip():
        raise InputError("place must not be blank")
    page = nzfetch.fetch_text(URL, timeout=15, max_bytes=3_000_000, allowed_hosts={"www.powerwater.com.au"})
    now = datetime.now(DARWIN)
    rows = schedule(page, now)
    service = args.service
    place = (args.place or "").strip().casefold()
    matches = [r for r in rows if (not service or r["service"].casefold() == service)
               and (place in r["region"].casefold() or place in r["suburbs"].casefold())]
    if not matches:
        raise InputError("no matching published planned work in this window. Supply status unknown")
    meta = provenance(URL, PUBLISHER, licence=TERMS, retrieved_at=now.isoformat())
    meta.update(total_planned=len(rows), matched=len(matches), paging_complete=True,
                timezone="Australia/Darwin (ACST, UTC+09:30)", through=(now + timedelta(days=14)).isoformat(), note=NOTE)
    return result_envelope(matches, meta)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    works = sub.add_parser("works", help="planned works in progress or starting within 14 days")
    works.add_argument("--place", help="substring of a region or suburb, case insensitive")
    works.add_argument("--service", choices=("power", "water", "vegetation-management"))
    works.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        data = lookup(args)
    except (InputError, nzfetch.FetchError, ValueError, OverflowError) as exc:
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 5
        else:
            code = 6
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(URL, PUBLISHER, licence=TERMS),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        meta = data["meta"]
        print(f"{meta['matched']} of {meta['total_planned']} planned notices through {meta['through']} ACST")
        print(NOTE)
        for row in data["results"]:
            print(f"\n{row['service']} · {row['region']} · {row['suburbs']} ({row['window']})")
            print(f"{row['starts_at']} to {row['scheduled_end']} ACST")
            print(row["impact"] or "Impact unknown")
            print(row["streets"] or "Streets unknown")
            if row["work_order"]:
                print(f"Work order {row['work_order']}")
        print(f"\n{PUBLISHER} · {URL} · retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
