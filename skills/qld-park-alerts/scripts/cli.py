#!/usr/bin/env python3
"""Read the Queensland Parks alert index, including scheduled notices."""
import argparse
from datetime import datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://parks.qld.gov.au/park-alerts"
OWNER = "State of Queensland"
AEST = timezone(timedelta(hours=10))
SCOPE = ("Index listings only, including future notices. Conditions and access are unknown "
         "beyond the linked notices. Dates are Queensland local (AEST, UTC+10).")
ATTRIBUTION = "© The State of Queensland (Department of the Environment, Tourism, Science and Innovation) 2017–2026"
ENTRY = re.compile(
    r'<dt data-id="(\d+)"><span class="fas fa-calendar"></span>\s*([^<]+)</dt>\s*'
    r'<dd>\s*<h4><a href="(https://parks\.qld\.gov\.au/park-alerts/\d+)">([^<]+)</a></h4>\s*'
    r'<dl>\s*<dt>Applies:</dt>\s*<dd>([^<]+)</dd>\s*<dt>Affected parks:</dt>\s*'
    r'<dd><ul class="parks">(.*?)</ul></dd>\s*</dl>\s*</dd>', re.S)
GROUP = re.compile(r'<h2 id="section-[^"]+">([^<]+) <small>\((\d+) alerts?\)</small></h2>'
                   r'\s*<dl class="calendar">(.*?)</dl>\s*(?=<p>|<!--|</div>|<h2|$)', re.S)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(value):
    value = " ".join(unescape(value).split())
    if not value:
        raise ValueError("Blank alert field")
    return value


def groups(section):
    found = GROUP.findall(section)
    if not found or len(found) != section.count('<dl class="calendar">'):
        raise ValueError("Missing or incomplete alert groups")
    for label, count, block in found:
        ids = re.findall(r'<dt data-id="(\d+)">', block)
        if len(ids) != int(count) or len(ids) != len(set(ids)):
            raise ValueError("Alert group count mismatch")
        yield clean(label), ids


def parse_index(html, today):
    total = re.search(r"There are (\d+) current park alerts\.", html)
    if not total or "</html>" not in html or "\ufffd" in html or 'rel="next"' in html:
        raise ValueError("Missing total, truncated or paged alert index")
    _, region, dates, parks, categories = html.split('<div class="view" id="')
    if not all(view.startswith(key + '">') for view, key in
               zip((region, dates, parks, categories), ("region", "date", "park", "category"))):
        raise ValueError("Unexpected alert views")
    records = {}
    for key, stamp, url, title, applies, names in ENTRY.findall(dates):
        listed = datetime.strptime(clean(stamp), "%d %b %Y").date()
        if listed > today or key in records or not re.fullmatch(r"(?:\s*<li>[^<]+</li>\s*)+", names):
            raise ValueError("Invalid date, duplicate ID or changed park list")
        affected = [clean(n) for n in re.findall(r"<li>([^<]+)</li>", names)]
        records[key] = dict(listed_date=listed.isoformat(), title=clean(title), url=url,
                            applies=clean(applies), parks=affected, regions=[], category=None)
    if (not records or len(records) != dates.count("<dt data-id") or
            len({r["url"] for r in records.values()}) != len(records) or
            records.keys() != set(re.findall(r'<dt data-id="(\d+)">', parks))):
        raise ValueError("Empty, duplicate or incomplete alert lists")
    for label, keys in groups(region):
        for key in keys:
            records[key]["regions"].append(label)
    for label, keys in groups(categories):
        for key in keys:
            if records[key]["category"]:
                raise ValueError("Duplicate category for alert")
            records[key]["category"] = label
    rows = list(records.values())
    if any(not r["regions"] or not r["category"] for r in rows):
        raise ValueError("Missing region or category")
    latest = max(r["listed_date"] for r in rows)
    if (today - datetime.fromisoformat(latest).date()).days > 7:
        raise ValueError("Newest listing is over seven days old. Index freshness unknown.")
    return rows, latest, int(total[1])


def normal(text):
    return " ".join(text.casefold().replace("’", "'").split())


def lookup(args, meta):
    html = nzfetch.fetch_text(URL, allowed_hosts={"parks.qld.gov.au"}, timeout=10, max_bytes=4_000_000)
    meta.update(provenance(URL, OWNER, licence="CC BY 4.0"))
    rows, latest, total = parse_index(html, datetime.now(AEST).date())
    matches = [r for r in rows if
               (not args.park or any(normal(args.park) in normal(p) for p in r["parks"])) and
               (not args.region or normal(args.region) in map(normal, r["regions"]))]
    matches.sort(key=lambda r: r["listed_date"], reverse=True)
    meta.update(latest_data=latest, advertised_total=total, parsed_total=len(rows),
                total_matches=len(matches), returned=min(args.limit, len(matches)),
                paging_complete=True, partial=total != len(rows), truncated=len(matches) > args.limit,
                scope=SCOPE, attribution=ATTRIBUTION)
    if meta["partial"]:
        meta["warning"] = f"Partial index. Page reports {total} alerts but lists {len(rows)} distinct notices."
    if not matches:
        raise InputError("No matching park or region in listed alerts. Local conditions unknown.")
    return result_envelope(matches[:args.limit], meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    area = parser.add_mutually_exclusive_group()
    area.add_argument("--park", help="substring of an affected park name")
    area.add_argument("--region", help="full Queensland Parks region name")
    parser.add_argument("--limit", type=int, default=10, help="1–250 newest matches")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER)
    try:
        args = parser.parse_args(argv)
        if not 1 <= args.limit <= 250 or any(x is not None and not x.strip() for x in (args.region, args.park)):
            raise InputError("Use a nonblank search and a limit of 1–250")
        data = lookup(args, meta)
    except InputError as exc:
        data = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        data = error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError) as exc:
        data = error_envelope(6, f"Unusable alert index. {exc}", meta)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], meta.get("warning", ""), URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(ATTRIBUTION, meta["licence"], URL)
        print(f"Latest listing {meta['latest_data']} · retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['total_matches']} matches on one page. {SCOPE}")
        if meta["partial"]:
            print(meta["warning"])
        for row in data["results"]:
            print(f"{row['listed_date']} · {row['category']} · {row['title']}")
            print("  Applies", row["applies"], "·", ", ".join(row["regions"]))
            print("  ", " / ".join(row["parks"]), row["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
