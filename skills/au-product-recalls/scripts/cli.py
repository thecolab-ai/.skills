#!/usr/bin/env python3
"""Read the Product Safety Australia recall RSS search."""
import argparse
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.productsafety.gov.au"
SITE = "https://" + HOST
FEED = SITE + "/rss/feed.xml/psa_recall"
OWNER = "Australian Competition and Consumer Commission"
LICENCE = "Source: Based on ACCC data or other content. © Commonwealth of Australia. CC BY 4.0 with exclusions."
COVERAGE = ("Partial RSS search. No register total or reliable next page. Check linked notices "
            "for serial lists, images and updates. Absence does not rule out a recall.")
FIELDS = {
    "Product description": "description",
    "Identifying features description": "identifying_features",
    "Reason the product is recalled": "reason",
    "The hazards to consumers": "hazards",
    "What consumers should do": "consumer_action",
}


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def parse_item(item):
    title = (item.findtext("title") or "").strip()
    url = item.findtext("link") or ""
    if not title or not url.startswith(SITE + "/recalls/") or url.endswith("/"):
        raise ValueError("Missing recall title or invalid link")
    date = parsedate_to_datetime(item.findtext("pubDate") or "").date()
    body = item.findtext("description") or ""
    stamp = re.search(r'<time datetime="(\d{4}-\d{2}-\d{2})T', body)
    if not stamp or stamp[1] != date.isoformat():
        raise ValueError("Missing or conflicting publication dates")
    parts = re.split(r'<h3 class="field__label">(.*?)</h3>', body)
    fields = {}
    for heading, block in zip(parts[1::2], parts[2::2]):
        key = FIELDS.get(heading)
        if not key or key in fields or 'class="field__item"' not in block:
            raise ValueError("Unrecognised RSS recall fields")
        # Keep distinct paragraphs and list items separate in the plain text.
        lines = re.split(r'</?(?:p|br|li|tr|td|div)\b[^>]*>', block, flags=re.I)
        lines = [" ".join(html.unescape(re.sub(r"<[^>]*>", "", s)).split()) for s in lines]
        fields[key] = "\n".join(filter(None, lines))
    if not all(fields.get(k) for k in ("description", "reason", "hazards", "consumer_action")):
        raise ValueError("Incomplete ACCC recall description")
    return dict(title=title, url=url, published=date.isoformat(),
                categories=[s.text for s in item.findall("category")], **fields)


def parse_feed(data):
    root = ET.fromstring(data)
    if root.tag != "rss" or root.findtext("channel/link") != SITE + "/":
        raise ValueError("Expected Product Safety Australia RSS")
    rows = [parse_item(item) for item in root.findall("channel/item")]
    if not rows:
        raise ValueError("No RSS items returned. Recall status unknown. Check the ACCC search.")
    if len(set(r["url"] for r in rows)) != len(rows):
        raise ValueError("Repeated ACCC notice link")
    dates = [r["published"] for r in rows]
    if dates != sorted(dates, reverse=True):
        raise ValueError("Unexpected RSS publication order")
    return rows


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="ACCC search terms (default latest recalls)")
    parser.add_argument("--limit", type=int, default=5, help="Return 1–100 notices")
    parser.add_argument("--json", action="store_true")
    url = FEED
    try:
        args = parser.parse_args(argv)
        params = {}
        if args.query is not None:
            query = args.query.strip()
            if not query or len(query) > 128:
                raise Invalid("Enter 1–128 characters for the ACCC search")
            params["query"] = query
        if not 1 <= args.limit <= 100:
            raise Invalid("--limit must be 1–100")
        params["sort_by"] = "accc_published_date"
        url += "?" + urlencode(params)
        data, _, final = nzfetch.fetch_bytes(url, timeout=10, allowed_hosts=[HOST])
        if final != url:
            raise ValueError("Unexpected RSS redirect")
        rows = parse_feed(data)
        latest = rows[0]["published"]
        age = (datetime.now(timezone.utc).date() - datetime.fromisoformat(latest).date()).days
        if age < -1 or (not args.query and age > 45):
            raise ValueError("Unexpected or stale ACCC publication date: " + latest)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=latest)
        meta.update(feed_count=len(rows), returned=min(args.limit, len(rows)),
                    register_total=None, paging_complete=False, coverage=COVERAGE,
                    search_url=SITE + "/recalls?" + urlencode(params))
        return result_envelope(rows[:args.limit], meta)
    except (Invalid, nzfetch.FetchError, ET.ParseError, ValueError, OverflowError) as exc:
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        else:
            code = 6
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        return error_envelope(code, message, provenance(url, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    payload = run(argv)
    meta = payload["meta"]
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], meta["source_url"], file=sys.stderr)
    else:
        print(meta["licence"], meta["source_url"], "retrieved", meta["retrieved_at"])
        print(f"Showing {meta['returned']} of {meta['feed_count']} feed items.", COVERAGE)
        for row in payload["results"]:
            print("\n", row["published"], row["title"], row["url"])
            for label, key in FIELDS.items():
                if key in row:
                    print(label, row[key], sep=" — ")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
