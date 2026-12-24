#!/usr/bin/env python3
"""Read public open activities in the Australian Health and TGA consultation hubs."""
import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch  # noqa: E402

HUBS = {"health": "consultations.health.gov.au", "tga": "consultations.tga.gov.au"}
FINDER = "/consultation_finder/?st=open"
API = "/api/2.4/json_search_results?st=open&fields=extended"
OWNERS = {"health": "Department of Health, Disability and Ageing", "tga": "Therapeutic Goods Administration"}
LICENCE = "Commonwealth copyright. Non-commercial use only. See Department of Health copyright notice."
NOTE = ("Open activities include standing forms and surveys. Dates have no published time or offset "
        "in these feeds. Check each listing for conditions and exact cutoffs.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def count(page, hub):
    title, = re.findall(r"<title>(.*?)</title>", page, re.S)
    match = re.fullmatch(r"Find activities - ([0-9]+) results? - (.*?) - Citizen Space", " ".join(title.split()))
    if not match or not match[2].endswith(OWNERS[hub]) or int(match[1]) == 0:
        raise ValueError(f"{hub} finder empty or changed")
    return int(match[1])


def field(item, key):
    value = item[key]
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError(f"Invalid activity field {key}")
    return value.strip()


def parse(items, hub, total, today, skipped=None):
    if not isinstance(items, list) or not items or len(items) != total:
        raise ValueError(f"Missing or incomplete {hub} list, expected {total} activities")
    rows = []
    seen = set()
    for index, item in enumerate(items, 1):
        try:
            if item["status"] != "open" or item["visibility"] != "public":
                raise ValueError("Unexpected activity status or visibility")
            link = field(item, "url")
            if (link in seen or not re.fullmatch("https://" + re.escape(HUBS[hub]) +
                                                r"/[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+/consult_view", link)):
                raise ValueError("Duplicate or unexpected consultation link")
            seen.add(link)
            start, end = (datetime.strptime(field(item, k), "%Y/%m/%d").date() for k in ("startdate", "enddate"))
            if not start <= today <= end:
                raise ValueError(f"Stale or inconsistent dates in {hub} open activities")
            rows.append(dict(hub=hub, title=field(item, "title"), activity_type=field(item, "type_string"),
                             start_date=start.isoformat(), end_date=end.isoformat(), url=link))
        except (KeyError, TypeError, ValueError) as exc:
            if skipped is None:
                raise
            skipped.append(f"{hub} activity {index}: {exc}")
    if not rows:
        raise ValueError(f"No readable public open activities for {hub}")
    return rows


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    cmd = parser.add_subparsers(required=True).add_parser("find", allow_abbrev=False)
    cmd.add_argument("title", nargs="?")
    cmd.add_argument("--hub", choices=list(HUBS))
    cmd.add_argument("--by", help="include closing dates through YYYY-MM-DD")
    cmd.add_argument("--json", action="store_true")
    hubs = list(HUBS)
    hub = hubs[0]
    try:
        args = parser.parse_args(argv)
        if args.hub:
            hubs = [args.hub]
        if args.title is not None and not plain(args.title):
            raise InputError("Supply title text or omit it")
        if args.by is not None:
            try:
                if datetime.strptime(args.by, "%Y-%m-%d").date().isoformat() != args.by:
                    raise ValueError
            except ValueError:
                raise InputError("Use a valid YYYY-MM-DD closing date")
        sources = {}
        for hub in hubs:
            host = HUBS[hub]
            url = "https://" + host + FINDER
            page = nzfetch.fetch_text(url, allowed_hosts={host}, timeout=12, max_bytes=2_000_000)
            sources[hub] = dict(source_url=url, publisher=OWNERS[hub], total=count(page, hub))
        # Both hubs request a five-second crawl delay between requests to the same host.
        time.sleep(5)
        rows, skipped = [], []
        for hub in hubs:
            host = HUBS[hub]
            items = nzfetch.fetch_json("https://" + host + API, allowed_hosts={host},
                                       timeout=12, max_bytes=3_000_000)
            now = datetime.now(timezone.utc)
            sources[hub]["retrieved_at"] = now.isoformat(timespec="seconds").replace("+00:00", "Z")
            rows.extend(parse(items, hub, sources[hub]["total"], now.astimezone(ZoneInfo("Australia/Sydney")).date(), skipped))
    except (ValueError, KeyError, TypeError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        meta = provenance("https://" + HUBS[hub] + FINDER, OWNERS[hub], licence=LICENCE)
        return error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))
    selected = [r for r in rows if (not args.by or r["end_date"] <= args.by)
                and (not args.title or plain(args.title) in plain(r["title"]))]
    selected.sort(key=lambda r: (r["end_date"], r["title"], r["url"]))
    note = NOTE if selected else "No matches in the checked listings. Other opportunities remain unknown. " + NOTE
    if skipped:
        note = f"Partial. Skipped {len(skipped)}: " + ", ".join(skipped) + ". " + note
    meta = provenance(sources[hubs[0]]["source_url"], " and ".join(OWNERS[h] for h in hubs), licence=LICENCE)
    meta.update(total=len(rows) + len(skipped), returned=len(selected), paging_complete=not skipped, sources=sources, note=note)
    return result_envelope(selected, meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(LICENCE)
        for hub, info in meta["sources"].items():
            print(f"{hub} | {info['publisher']} | {info['source_url']} | {info['total']} at {info['retrieved_at']}")
        print(f"{meta['returned']} matches in {meta['total']} listings. {meta['note']}")
        for row in data["results"]:
            print(f"\n{row['start_date']} to {row['end_date']} | {row['hub']} | {row['activity_type']}")
            print(row["title"], "|", row["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
