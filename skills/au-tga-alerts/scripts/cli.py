#!/usr/bin/env python3
"""Find recent Australian TGA market actions or safety alerts in RSS."""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.tga.gov.au"
BASE = "https://" + HOST
OWNER = "Therapeutic Goods Administration (TGA)"
LICENCE = "© Commonwealth of Australia. Distribution and commercialisation require prior written approval."
FEEDS = {
    "market": ("market-actions", "TGA - Market actions", "/safety/recalls-and-other-market-actions/market-actions/"),
    "safety": ("safety-alerts", "TGA - Safety alerts", "/safety/safety-monitoring-and-information/safety-alerts/"),
}
SCOPE = ("Partial coverage of recent TGA publications. Significant or consumer-level market actions "
         "and safety alerts are separate feeds. Neither is the full recall database.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def parse(data, feed, today):
    _, title, prefix = FEEDS[feed]
    root = ET.fromstring(data)
    if root.tag != "rss" or root.findtext("channel/title") != title or len(root.findall("channel")) != 1:
        raise ValueError("Unexpected TGA feed")
    records = []
    seen = set()
    for item in root.findall("channel/item"):
        fields = {}
        for key in ("link", "title", "description", "pubDate"):
            value = (item.findtext(key) or "").strip()
            if len(item.findall(key)) != 1 or not value:
                raise ValueError("Missing or repeated item field: " + key)
            fields[key] = value
        url = fields["link"]
        if not re.fullmatch(re.escape(BASE + prefix) + "[a-z0-9-]+", url) or url in seen:
            raise ValueError("Unexpected or duplicate alert link")
        seen.add(url)
        stamp = parsedate_to_datetime(fields["pubDate"])
        if stamp.strftime("%z") not in {"+1000", "+1100"} or (stamp.date() - today).days > 1:
            raise ValueError("Unexpected publication date or offset")
        records.append(dict(feed=feed, title=fields["title"], summary=fields["description"],
                            published=stamp.isoformat(), url=url))
    if len(records) != 50:
        raise ValueError("Expected 50 TGA feed entries. Feed may be incomplete.")
    records.sort(key=lambda r: r["published"], reverse=True)
    latest = records[0]["published"][:10]
    if (today - datetime.fromisoformat(latest).date()).days > 120:
        raise ValueError("Newest publication is over 120 days old. Feed currency unknown.")
    return records


def run(argv):
    parser = Parser(description=__doc__)
    parser.add_argument("feed", choices=FEEDS)
    parser.add_argument("query", nargs="?", help="Substring of headline or summary")
    parser.add_argument("--limit", type=int, default=10, help="Show up to 1–50 entries")
    parser.add_argument("--json", action="store_true")
    url = BASE + "/feeds/alert/market-actions.xml"
    try:
        args = parser.parse_args(argv)
        url = BASE + "/feeds/alert/" + FEEDS[args.feed][0] + ".xml"
        term = (args.query or "").strip().casefold()
        if not 1 <= args.limit <= 50 or (args.query is not None and not term):
            raise Invalid("Use a nonblank search term and a limit of 1–50")
        data, _, final = nzfetch.fetch_bytes(url, timeout=12, max_bytes=500_000, allowed_hosts=[HOST])
        if final != url:
            raise ValueError("Unexpected redirect from TGA feed")
        items = parse(data, args.feed, datetime.now(timezone.utc).date())
        matches = [r for r in items if any(term in r[k].casefold() for k in ("title", "summary"))]
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=items[0]["published"][:10])
        meta.update(scope=SCOPE, paging_complete=False, feed_count=len(items),
                    oldest_publication=items[-1]["published"][:10],
                    matches=len(matches), returned=min(args.limit, len(matches)))
        if not matches:
            meta["warning"] = "No headline or summary matched in this feed. Other notices and batch details unknown."
        return result_envelope(matches[:args.limit], meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER, licence=LICENCE))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, ET.ParseError, OverflowError, TypeError) as exc:
        return error_envelope(6, f"Invalid RSS: {exc}", provenance(url, OWNER, licence=LICENCE))


def main(argv):
    result = run(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], meta["source_url"], file=sys.stderr)
    else:
        print(LICENCE, meta["source_url"], "retrieved", meta["retrieved_at"])
        print(meta["scope"])
        print("{returned} shown of {matches} matches in {feed_count} items • "
              "{oldest_publication} to {latest_data}".format(**meta))
        if "warning" in meta:
            print(meta["warning"])
        for row in result["results"]:
            print(row["published"], row["title"], row["summary"], row["url"], sep="\n")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
