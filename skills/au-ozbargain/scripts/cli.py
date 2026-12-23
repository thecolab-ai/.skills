#!/usr/bin/env python3
"""Read one public OzBargain deal feed without following deal links."""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from xml.etree import ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SITE = "https://www.ozbargain.com.au"
FEEDS = {"new": SITE + "/deals/feed", "front": SITE + "/feed"}
OZ = "{" + SITE + "}"
TERMS = "Individual consumer use is non-commercial. " + SITE + "/wiki/help:terms"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def timestamp(value):
    if value is None:
        return None
    date = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if date.tzinfo is None:
        raise ValueError("missing deal time offset")
    return date.isoformat()


def parse_item(item):
    title = item.findtext("title", "").strip()
    link = item.findtext("link", "")
    tags = [c.text.strip() for c in item.findall("category") if c.text and c.text.strip()]
    meta = item.find(OZ + "meta")
    if not title or not tags or not re.fullmatch(re.escape(SITE) + r"/node/[0-9]+", link) or meta is None:
        raise ValueError("missing or malformed deal fields")
    posted = parsedate_to_datetime(item.findtext("pubDate", ""))
    if posted.tzinfo is None:
        raise ValueError("missing publication time offset")
    flags = []
    for msg in item.findall(OZ + "title-msg"):
        if not msg.get("type") or not msg.text:
            raise ValueError("missing deal flag")
        flags.append({"type": msg.get("type"), "text": msg.text})
    counts = {}
    for key in ("votes-pos", "votes-neg", "comment-count"):
        value = meta.get(key, "")
        if not re.fullmatch("[0-9]+", value):
            raise ValueError(f"invalid {key}")
        counts[key.replace("-", "_")] = int(value)
    return {
        "title": title, "url": link, "categories": tags, "posted": posted.isoformat(),
        "starting": timestamp(meta.get("starting")), "expiry": timestamp(meta.get("expiry")),
        "flags": flags, **counts,
    }


def parse_feed(xml, url, query, now):
    if "<!DOCTYPE" in xml:
        raise ValueError("unexpected document type")
    root = ET.fromstring(xml)
    channel = root.find("channel")
    if root.tag != "rss" or channel is None or channel.findtext("link") != url:
        raise ValueError("unexpected deal feed")
    if channel.find("{*}link[@rel='next']") is not None:
        raise ValueError("unexpected paged feed")
    rows = [parse_item(item) for item in channel.findall("item")]
    if not rows or len({r["url"] for r in rows}) != len(rows):
        raise ValueError("empty feed or duplicate deals")
    latest = max(datetime.fromisoformat(r["posted"]) for r in rows)
    # Front-page posts can resurface years after publication. Check only the newest.
    if not now - timedelta(hours=24) <= latest <= now + timedelta(minutes=10):
        raise ValueError("stale or future-dated feed, latest post " + latest.isoformat())
    matches = [r for r in rows if any(query.casefold() in s.casefold()
                                     for s in [r["title"], *r["categories"]])]
    meta = provenance(url, "OzBargain", licence=TERMS, latest_data=latest.isoformat(),
                      retrieved_at=now.isoformat())
    meta.update(feed_count=len(rows), match_count=len(matches), query=query,
                feed_complete=True, scope="One RSS snapshot only. Deal availability unverified.")
    return result_envelope(matches, meta)


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--feed", choices=FEEDS, default="new", help="new deals or front page")
    parser.add_argument("--query", help="substring of the title or any category/tag")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    url = SITE + "/"
    try:
        args = parser.parse_args(argv)
        url = FEEDS[args.feed]
        query = (args.query or "").strip()
        if args.query is not None and not query:
            raise InputError("provide a non-empty query")
        xml = nzfetch.fetch_text(url, timeout=10, allowed_hosts={"www.ozbargain.com.au"},
                                 max_bytes=1_000_000)
        return parse_feed(xml, url, query, datetime.now(timezone.utc))
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, "OzBargain", licence=TERMS),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, ET.ParseError, OverflowError) as exc:
        code, message = 6, f"cannot read deal feed: {exc}"
    return error_envelope(code, message, provenance(url, "OzBargain", licence=TERMS))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{meta['source_url']} retrieved {meta['retrieved_at']} | newest post {meta['latest_data']}")
        print(f"{meta['match_count']} matches in {meta['feed_count']} posts. {meta['scope']}")
        for row in data["results"]:
            flags = " ".join(f"[{f['type']}: {f['text']}]" for f in row["flags"])
            print(f"{flags} {row['title']}\n  {row['url']} | posted {row['posted']}")
            print(f"  Starts {row['starting'] or 'unknown'} | expires {row['expiry'] or 'unknown'}"
                  f" | +{row['votes_pos']} -{row['votes_neg']} | {row['comment_count']} comments")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
