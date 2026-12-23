#!/usr/bin/env python3
"""Read Hydro Tasmania's regional lake level tables."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.hydro.com.au"
URL = ROOT + "/water/water-information"
OWNER = "Hydro Tasmania"
ZONE = "Australia/Hobart"
LICENCE = "CC BY 3.0 Australia"
# The page describes 40 waterways. Reject omissions even in otherwise valid HTML.
REGIONS = {"North": 1, "North West": 7, "Central Plateau": 7, "Upper Derwent Valley": 9,
           "Lower Derwent Valley": 5, "West Coast": 9, "South West": 2}
WARNING = ("Raw telemetry, accuracy and current conditions unverified. Metres from full "
           "is neither water depth nor storage percentage. Blank comments convey no spill status.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(cell):
    return " ".join("".join(cell.itertext()).split())


def parse(page, regions):
    start = 'id="lake_levels"'
    section, end, _ = page.partition(start)[2].partition('id="water_flow_levels"')
    if not end or page.count(start) != 1 or "</html>" not in page:
        raise ValueError("Incomplete lake level section")
    if re.search(r'pagination|rel="next"|load more|next page', section, re.I):
        raise ValueError("Unexpected pagination")
    notice, = re.findall(r'<span class="footer-legal__copyright">([^<]+)</span>', page)
    stamp, = re.findall(r"<span>Last updated: ([^<]+)</span>", section)
    updated = datetime.strptime(re.sub(r"^(\d+)(st|nd|rd|th) ", r"\1 ", stamp), "%d %B %Y").date()
    counts = {}
    rows = []
    for fragment in re.findall(r"<table>.*?</table>", section, re.S):
        table = ET.fromstring(fragment)
        if [text(c) for c in table.findall("thead/tr/th")] != ["Lake", "Metres from full", "Comment"]:
            raise ValueError("Unexpected lake table headings")
        title, *items = table.findall("tbody/tr")
        region = text(title)
        if region in counts or title.get("class") != "table-title-row":
            raise ValueError("Repeated or missing region heading")
        counts[region] = len(items)
        for tr in items:
            lake, level, comment = tr.findall("td")
            anchor, = lake.findall("a")
            link = anchor.get("href", "")
            metres = text(level)
            if (not text(lake) or not re.fullmatch(r"/docs/lakelevels/Web_Lakes_[A-Z0-9_]+\.pdf", link)
                    or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", metres)):
                raise ValueError("Invalid lake name, chart or level")
            rows.append(dict(region=region, lake=text(lake), metres_from_full=metres,
                             comment=text(comment) or None, chart_url=ROOT + link))
    if (counts != regions or section.count("<table") != len(regions)
            or len({r["chart_url"] for r in rows}) != len(rows)
            or len({r["lake"] for r in rows}) != len(rows)):
        raise ValueError("Incomplete, duplicate or changed regional coverage")
    return updated, html.unescape(notice), rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--lake", help="case-insensitive substring")
    parser.add_argument("--region", type=str.title, choices=list(REGIONS))
    parser.add_argument("--json", action="store_true")
    retry = None
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.lake is not None and not args.lake.strip():
            raise InputError("Supply a lake name")
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.hydro.com.au"}, timeout=12, max_bytes=2_000_000)
        updated, notice, rows = parse(page, REGIONS)
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=updated.isoformat())
        age = (datetime.now(ZoneInfo(ZONE)).date() - updated).days
        meta.update(copyright=notice, listed=len(rows), paging_complete=True, timezone=ZONE,
                    age_calendar_days=age, warning=WARNING)
        if age < 0 or age > 1:
            raise ValueError("Lake table update outside today or yesterday in Tasmania")
        if args.region:
            rows = [r for r in rows if r["region"] == args.region]
        if args.lake:
            rows = [r for r in rows if args.lake.strip().casefold() in r["lake"].casefold()]
        if not rows:
            raise InputError("No matching waterway in Hydro Tasmania's lake tables")
        meta["returned"] = len(rows)
    except InputError as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing system timezone data for Australia/Hobart"
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except (ValueError, ET.ParseError) as exc:
        code, message = 6, f"Hydro Tasmania table error: {exc}"
    else:
        if "--json" in argv:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(f"{OWNER} | {len(rows)} of {meta['listed']} waterways | Updated {updated} {ZONE}")
            print(WARNING)
            for row in rows:
                print(f"{row['region']} | {row['lake']} | {row['metres_from_full']} m from full | {row['comment'] or 'No comment'}")
                print(row["chart_url"])
            print(notice, LICENCE, URL, meta["retrieved_at"], sep="\n")
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
