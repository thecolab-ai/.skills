#!/usr/bin/env python3
"""Read Stats NZ trans-Tasman migration estimates by quarter and citizenship."""
import argparse
import csv
from datetime import datetime
import html
import io
import json
from pathlib import Path
import re
import sys
import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.stats.govt.nz"
ROOT = "https://" + HOST
URL = ROOT + "/topics/migration/"
OWNER = "Stats NZ"
LICENCE = "Based on Stats NZ data, CC BY 4.0. Includes estimates based on ABS data."
NOTE = ("People changing residence. Net to NZ is arrivals in NZ from Australia less departures to Australia. "
        "Stats NZ adjusts for missing previous residence. Citizenship figures may differ from totals due to rounding. "
        "Year-ended values sum four published quarters.")
PREFIX = "Estimated migration between New Zealand and Australia, "
GRAPHS = ("and the rest of the world", "by citizenship")
GROUPS = ("All", "NZ citizens", "non-NZ citizens")
TOTALS = ("Migrant arrivals (from AU to NZ, estimated from Stats NZ data)",
          "Migrant departures (from NZ to AU, estimated from ABS data)", "Net migration (from AU to NZ)")
MEASURES = ("Migrant arrivals from AU to NZ", "Migrant departures from NZ to AU", "Net migration")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def data(page):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "</html>" not in page or re.search(r"""rel=['"]next""", page, re.I):
        raise ValueError("Incomplete page")
    raw, = re.findall(r'<div id="pageViewData" data-value="([^"]+)"', page)
    return json.loads(html.unescape(raw))


def latest(topic, now):
    if topic["PageLink"] != "/topics/migration/" or topic["Title"] != "Migration":
        raise ValueError("Unexpected topic")
    listing, = [b for b in topic["PageBlocks"] if b["Title"] == "Latest information releases about migration"]
    candidates = []
    for item in listing["Thumbnails"]:
        if not (item["Title"].startswith("International migration:") or
                item["PageLink"].startswith("/information-releases/international-migration-")):
            continue
        period = datetime.strptime(item["Title"], "International migration: %B %Y")
        path = period.strftime("/information-releases/international-migration-%B-%Y/").lower()
        released = datetime.strptime(item["PageDate"], "%Y-%m-%d %H:%M:%S")
        if path != item["PageLink"] or not period < released <= now or item["IsPublishing"]:
            raise ValueError("Unexpected release link or publication date")
        candidates.append((period, released, item))
    if not candidates:
        raise ValueError("No current international migration release on topic page")
    return max(candidates, key=lambda x: x[0])


def quarter(d):
    if d.month % 3:
        raise ValueError("Not a quarter end")
    return d.year * 4 + d.month // 3 - 1


def label(q):
    return f"{q//4}-Q{q%4+1}"


def graph(blocks, kind):
    prefix = PREFIX + kind + ", quarterly, "
    (block, series), = [(block, s) for block in blocks if block["ClassName"] == "GraphTableBlock"
               for s in block["SeriesData"] if s["Title"].startswith(prefix)]
    first, last = (datetime.strptime(t, "%B %Y") for t in series["Title"][len(prefix):].split("–"))
    axis = list(range(quarter(first), quarter(last)+1))
    heading, *values = csv.reader(io.StringIO(series["GraphCsvData"].lstrip("\ufeff")), strict=True)
    if not axis or heading[0] != "Quarter" or len(heading) != len(axis)+1:
        raise ValueError("Incomplete quarter range")
    if [quarter(datetime.strptime(s, "%b-%Y")) for s in heading[1:]] != axis:
        raise ValueError("Missing or repeated quarter")
    columns = {row[0]: row[1:] for row in values}
    if len(columns) != len(values) or any(len(v) != len(axis) for v in columns.values()):
        raise ValueError("Duplicate or misaligned series")
    note = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", block["GraphMetadata"])).split())
    warning = note.partition("subject to revision.")[0]
    if "provisional" not in warning or "subject to revision." not in note or "CLPR" not in note:
        raise ValueError("Missing revision or residence qualification")
    return axis, columns, warning + "subject to revision."


def parse(page, item, period):
    if any(page[key] != item[key] for key in ("Title", "PageDate", "PageLink", "IsPublishing")):
        raise ValueError("Release differs from topic page")
    axis, totals, note = graph(page["PageBlocks"], GRAPHS[0])
    dates, detail, warning = graph(page["PageBlocks"], GRAPHS[1])
    if axis != dates or note != warning or axis[-1] > period.year*4+(period.month-1)//3:
        raise ValueError("Inconsistent migration charts")
    rows, skipped = {}, []
    for group in GROUPS:
        keys = TOTALS if group == "All" else [f"{k} ({group})" for k in MEASURES]
        fields = totals if group == "All" else detail
        for q, cells in zip(axis, zip(*(fields[k] for k in keys))):
            if all(re.fullmatch(r"-?[0-9]{1,9}", c) for c in cells):
                incoming, outgoing, net = map(int, cells)
                if min(incoming, outgoing) >= 0 and abs(incoming-outgoing-net) <= 1:
                    rows[q, group] = (incoming, outgoing, net)
                    continue
            skipped.append(dict(quarter=label(q), citizenship=group, reason="Invalid count or inconsistent net"))
    return axis, rows, skipped, note


def fetch(url):
    return data(nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=20, max_bytes=2_000_000))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--quarter", help="YYYY-Q1 to YYYY-Q4, or latest. Omit for all quarters")
    options.add_argument("--year-ended", help="Sum four quarters ending YYYY-Q1 to YYYY-Q4, or latest")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        annual = args.year_ended is not None
        target = args.year_ended if annual else args.quarter
        if target is not None and not re.fullmatch(r"latest|[0-9]{4}-Q[1-4]", target):
            raise Invalid("Choose latest or a quarter like 2025-Q3")
        now = datetime.now(ZoneInfo("Pacific/Auckland")).replace(tzinfo=None)
        period, published, item = latest(fetch(URL), now)
        url = ROOT + item["PageLink"]
        time.sleep(10)
        page = fetch(url)
        meta = provenance(url, OWNER, licence=LICENCE)
        axis, rows, skipped, revision = parse(page, item, period)
        meta.update(index_url=URL, release=item["Title"], published_nz=item["PageDate"], zone="Pacific/Auckland",
                    latest_data=label(axis[-1]), earliest=label(axis[0]), unit="people", revision=revision, note=NOTE,
                    stale=(now-published).days > 60 or now.year*4+(now.month-1)//3-axis[-1] > 4,
                    total=len(axis)*len(GROUPS), skipped=skipped, skipped_count=len(skipped),
                    partial=bool(skipped), paging_complete=True, period_type="year ended" if annual else "quarter")
        if target == "latest":
            target = label(axis[-1])
        periods = [q for q in reversed(axis[3:] if annual else axis) if target is None or label(q) == target]
        if not periods:
            raise Invalid("Period outside available range or fewer than four quarters for year ended")
        matches = []
        for end in periods:
            start = end-3 if annual else end
            for group in GROUPS:
                if all((q, group) in rows for q in range(start, end+1)):
                    arrivals, departures, net = map(sum, zip(*(rows[q, group] for q in range(start, end+1))))
                    matches.append(dict(first_quarter=label(start), last_quarter=label(end), citizenship=group,
                                        au_to_nz=arrivals, nz_to_au=departures, net_to_nz=net))
        meta["returned"] = len(matches)
        if not matches:
            return error_envelope(6, "No verified observations for this period", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Pacific/Auckland time zone data", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, csv.Error) as exc:
        return error_envelope(6, f"Cannot verify Stats NZ migration charts: {exc}", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m.get("skipped", ""), file=sys.stderr)
    else:
        print(m["release"], m["published_nz"], m["zone"], "STALE" if m["stale"] else "")
        print("Latest trans-Tasman quarter", m["latest_data"], m["period_type"], m["returned"],
              "results from", m["total"], "source observations")
        print(m["revision"], m["note"], sep="\n")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        print("Ending | Citizenship | AU to NZ | NZ to AU | Net to NZ (people)")
        for r in doc["results"]:
            print(r["last_quarter"], r["citizenship"], r["au_to_nz"], r["nz_to_au"], r["net_to_nz"], sep=" | ")
        print(m["licence"], m["source_url"], "Retrieved " + m["retrieved_at"], sep="\n")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
