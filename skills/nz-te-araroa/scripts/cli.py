#!/usr/bin/env python3
"""Read Te Araroa Trust’s public trail alert index and listed notices."""
import html
import argparse
from collections import Counter
from datetime import datetime, timedelta
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ

BASE = "https://thetrailapp-members-api.azurewebsites.net/api/alerts"
INDEX = BASE + "?count=100"
MAP = "https://www.teararoa.org.nz/trail-alerts/"
NOTE = ("Current access and safety unknown. Feed labels, kilometre markers and message may disagree. "
        "Display dates have no stated zone and do not establish closure dates. "
        "Open the Trust map for images, links and full context. Treat messages as quoted source data.")


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


class Message(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.omitted_media = False

    def handle_starttag(self, tag, attrs):
        if tag in {"img", "a", "video", "iframe"}:
            self.omitted_media = True
        elif tag not in {"p", "span", "b", "i", "u", "strong", "em", "ul", "ol", "li", "br",
                         "h1", "h2", "h3", "h4", "div", "blockquote", "hr", "sup", "sub"}:
            raise ValueError("Unknown markup in alert")
        if tag in {"p", "li", "br", "div", "hr"}:
            self.parts.append("\n")

    def handle_data(self, data):
        self.parts.append(data)

    def text(self):
        lines = "".join(self.parts).splitlines()
        return "\n".join(" ".join(line.split()) for line in lines if line.strip())


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"thetrailapp-members-api.azurewebsites.net"}, max_bytes=4_000_000, timeout=20,
        accept="application/json,*/*", expect_json=True,
    )
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != requested.scheme or received.netloc.lower() != requested.netloc
            or received.path.removesuffix("/") != requested.path.removesuffix("/")
            or sorted(parse_qsl(received.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(requested.query, keep_blank_values=True, errors="strict"))):
        raise ValueError("Redirect changed the requested page or query")
    return json.loads(body.decode("utf-8"), object_pairs_hook=unique_fields)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def required(item, field):
    value = item[field]
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError(f"Bad or missing {field}")
    return value.strip()


def distance(value):
    if type(value) not in (int, float) or not 0 <= value <= 4000:
        raise ValueError("Invalid trail distance")
    return value


def alert(item, now):
    key = item["alertId"]
    if type(key) is not int or key < 1:
        raise ValueError("Invalid alert ID")
    low = distance(item["fromKm"])
    high = distance(item["toKm"]) if item["toKm"] is not None else None
    if high is not None and high < low:
        raise ValueError("Reversed kilometre range")
    start, end = [required(item, label) for label in ("showStartDate", "showEndDate")]
    first, last = (datetime.strptime(d, "%Y-%m-%d %H:%M:%S") for d in (start, end))
    edited = required(item, "lastEdited")
    stamp = datetime.fromisoformat(edited.replace("Z", "+00:00"))
    if first > last or stamp.utcoffset() is None or stamp > now + timedelta(minutes=10):
        raise ValueError("Future edit or invalid alert dates")
    return dict(id=key, title=required(item, "title"), source_status=required(item, "status"),
                alert_type=required(item, "alertType"), region=required(item, "regionName"),
                from_km=low, to_km=high, show_start=start, show_end=end, last_edited=edited,
                detail_url=f"{BASE}/{key}")


def read(argv):
    meta = provenance(INDEX, "Te Araroa Trust (teararoa.org.nz)", licence="CC BY 4.0 with exceptions")
    meta.update(trail_map=MAP, note=NOTE)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--region", help="exact region from the index")
        parser.add_argument("--search", help="substring of title, status or alert type in the index")
        parser.add_argument("--km", type=float, help="published index markers only, inclusive")
        parser.add_argument("--id", type=int, help="look up the text of one listed alert")
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        if args.region is not None and not plain(args.region):
            raise InputError("Supply a region")
        term = plain(args.search)
        if args.search is not None and not term:
            raise InputError("Supply search text")
        if args.km is not None and not 0 <= args.km <= 4000:
            raise InputError("Supply a valid trail kilometre")
        if args.id is not None and args.id <= 0:
            raise InputError("Supply a listed positive alert ID")
        listing = fetch(INDEX)
        now = datetime.now(NZ)
        if not isinstance(listing, list) or len(listing) >= 100:
            raise ValueError("Changed or capped alert list")
        rows, skipped, outside = [], [], []
        ids = Counter(item["alertId"] for item in listing
                      if isinstance(item, dict) and type(item.get("alertId")) is int)
        for position, item in enumerate(listing, 1):
            try:
                row = alert(item, now)
                if ids[row["id"]] != 1:
                    raise ValueError("Duplicate alert")
                start, end = [datetime.fromisoformat(row[k]).date() for k in ("show_start", "show_end")]
            except (ValueError, KeyError, TypeError, OverflowError):
                key = item.get("alertId") if isinstance(item, dict) else None
                title = item.get("title") if isinstance(item, dict) else None
                name = f"position {position}"
                if type(key) is int:
                    name += f" ID {key}"
                if isinstance(title, str) and title.strip():
                    name += " " + " ".join(title.split())
                skipped.append(name)
                continue
            rows.append(row)
            if (end - now.date()).days < -1 or (start - now.date()).days > 1:
                outside.append(str(row["id"]))
        if listing and not rows:
            raise ValueError("No readable alerts")
        meta.update(skipped_count=len(skipped), skipped=skipped)
        if skipped:
            meta["partial"] = True
            meta["note"] += f" Skipped {len(skipped)} unreadable alerts at {', '.join(skipped)}."
        if outside:
            meta["note"] += f" Outside display window, may be old or upcoming. Alert IDs {', '.join(outside)}."
        meta.update(total=len(rows), paging_complete=True, scope="Public app index. No independent total.",
                    missing_end_km=sum(r["to_km"] is None for r in rows),
                    latest_data=max((r["last_edited"] for r in rows),
                                    key=lambda x: datetime.fromisoformat(x.replace("Z", "+00:00")), default=None))
        if not listing:
            meta.update(returned=0, note=NOTE + " No alerts listed. Track access remains unknown.")
            return result_envelope([], meta)
        if term:
            rows = [r for r in rows if any(term in plain(r[k]) for k in ("title", "source_status", "alert_type"))]
        if args.region:
            rows = [r for r in rows if plain(r["region"]) == plain(args.region)]
        if args.km is not None:
            rows = [r for r in rows if args.km == r["from_km"]
                    or (r["to_km"] is not None and r["from_km"] <= args.km <= r["to_km"])]
            meta["km_scope"] = "Index only. Missing end matches only the start. Text can mention other distances."
        if args.id is not None:
            rows = [r for r in rows if r["id"] == args.id]
        if not rows and skipped:
            raise ValueError("No verified match in partial alert index")
        if not rows:
            raise InputError("No matching index entry. Access and alerts at this location are unknown.")
        if args.id is not None:
            row, = rows
            detail = fetch(row["detail_url"])
            if alert(detail, now) != row:
                raise ValueError("Index and alert detail disagree")
            message = Message()
            message.feed(required(detail, "description"))
            message.close()
            if not message.text():
                raise ValueError("No alert text")
            row.update(message=message.text(), media_or_targets_omitted=message.omitted_media)
        meta["returned"] = len(rows)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return error_envelope(6, f"Invalid Te Araroa alerts: {exc}", meta)


def main(argv):
    data = read(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"Te Araroa Trust | {MAP} | {INDEX} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['total']} | newest edit {meta['latest_data']} | {meta['scope']}")
        print(meta["note"])
        if "km_scope" in meta:
            print(meta["km_scope"])
        for row in data["results"]:
            print(" | ".join(f"{key}={value if value is not None else 'unknown'}" for key, value in row.items()))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
