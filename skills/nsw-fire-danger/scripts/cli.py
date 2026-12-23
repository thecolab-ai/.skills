#!/usr/bin/env python3
"""NSW fire weather district snapshot from RFS RSS."""
import argparse
import json
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SOURCE_URL = "https://www.rfs.nsw.gov.au/feeds/fdrTobanRSS.xml"
PUBLISHER = "NSW Rural Fire Service"
CREDIT = "© State of New South Wales (NSW Rural Fire Service). For current information go to www.rfs.nsw.gov.au."
NOTICE = ("Snapshot only. Conditions and bans can change. Tomorrow's entries may be provisional, "
          "including a 'No' ban flag. Finalisation is unknown. This feed cannot establish permission to burn.")
ZONE = "Australia/Sydney"
RATINGS = {"NONE", "MODERATE", "HIGH", "EXTREME", "CATASTROPHIC"}
FIELDS = {"NAME", "REGIONNUMBER", "COUNCILS", "DANGERLEVELTODAY", "DANGERLEVELTOMORROW",
          "FIREBANTODAY", "FIREBANTOMORROW"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def required(node, tag):
    children = node.findall(tag)
    if len(children) != 1 or len(children[0]) or not (children[0].text or "").strip():
        raise ValueError(f"Missing or malformed {tag}")
    return children[0].text.strip()


def district(item, today):
    fields = {}
    for pair in required(item, "description").strip('"').split("<br />"):
        key, sep, value = pair.strip().partition(":")
        if not sep or key in fields:
            raise ValueError("Malformed district fields")
        fields[key] = value.strip()
    if fields.keys() != FIELDS or required(item, "title") != fields["NAME"]:
        raise ValueError("District name or fields changed")
    number = int(fields["REGIONNUMBER"])
    councils = [s.strip() for s in fields["COUNCILS"].split(";")] if fields["COUNCILS"] else []
    if "" in councils or (not councils and fields["NAME"] != "ACT"):
        raise ValueError("Missing council data")
    row = {"region_number": number, "district": fields["NAME"], "councils": councils}
    for offset, day in enumerate(("today", "tomorrow")):
        rating = fields["DANGERLEVEL" + day.upper()]
        ban = fields["FIREBAN" + day.upper()]
        if rating not in RATINGS or ban not in ("Yes", "No"):
            raise ValueError(f"Unknown {day} rating or ban for {fields['NAME']}")
        row[day] = {"date": (today + timedelta(days=offset)).isoformat(),
                    "rating": rating, "total_fire_ban": ban}
    return row


def parse_feed(xml, now):
    root = ET.fromstring(xml)
    channel = root.find("channel")
    if (root.tag != "rss" or len(root.findall("channel")) != 1 or "\ufffd" in xml
            or required(channel, "title") != "NSW Rural Fire Service - Fire Danger Ratings and Total Fire Ban Feed"):
        raise ValueError("Unexpected RSS feed")
    stamp = required(channel, "pubDate")
    issued = parsedate_to_datetime(stamp)
    zone = ZoneInfo(ZONE)
    if issued.tzinfo is None or issued > now or issued.astimezone(zone).date() != now.astimezone(zone).date():
        raise ValueError(f"Stale, future or unzoned RFS publication time ({stamp}). Current ratings unknown")
    rows = [district(item, issued.astimezone(zone).date()) for item in channel.findall("item")]
    if (len(rows) != 21 or {r["region_number"] for r in rows} != set(range(1, 22))
            or len({r["district"].casefold() for r in rows}) != 21
            or any(link.get("rel") == "next" for link in root.iter())):
        raise ValueError("Incomplete, duplicate or paged districts. Expected regions 1 to 21")
    return stamp, required(channel, "copyright"), rows


def lookup(args):
    xml = nzfetch.fetch_text(SOURCE_URL, timeout=10, allowed_hosts=["www.rfs.nsw.gov.au"])
    stamp, copyright_text, rows = parse_feed(xml, datetime.now(timezone.utc))
    selected = rows
    if args.district is not None:
        selected = [r for r in rows if r["district"].casefold() == args.district.strip().casefold()]
    if args.council is not None:
        selected = [r for r in rows if any(c.casefold() == args.council.strip().casefold() for c in r["councils"])]
    if not selected:
        raise InputError("Unknown district or council. Run ratings without filters for exact RFS labels.")
    meta = provenance(SOURCE_URL, PUBLISHER, licence="CC BY 4.0", latest_data=stamp)
    meta.update(time_zone=ZONE, total_districts=len(rows), returned=len(selected), paging_complete=True,
                attribution=CREDIT, copyright=copyright_text, notice=NOTICE)
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    cmd = parser.add_subparsers(required=True).add_parser("ratings", help="show RFS ratings and ban flags")
    options = cmd.add_mutually_exclusive_group()
    options.add_argument("--district", help="exact RFS fire weather area")
    options.add_argument("--council", help="exact council label as listed by RFS")
    cmd.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        data = lookup(args)
    except (InputError, nzfetch.FetchError, ET.ParseError, ValueError, OverflowError, ZoneInfoNotFoundError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(SOURCE_URL, PUBLISHER, licence="CC BY 4.0"),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        meta = data["meta"]
        print(f"Published {meta['latest_data']} | Retrieved {meta['retrieved_at']} | {SOURCE_URL}")
        print(f"{meta['returned']} of {meta['total_districts']} districts (complete feed) | {ZONE}")
        print(NOTICE)
        for row in data["results"]:
            print(row["district"], " / ".join(row["councils"]), sep="  ")
            for day in (row["today"], row["tomorrow"]):
                print(f"  {day['date']}  {day['rating']}  Total fire ban: {day['total_fire_ban']}")
        print(CREDIT, meta["copyright"], sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
