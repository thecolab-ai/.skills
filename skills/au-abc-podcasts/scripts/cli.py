#!/usr/bin/env python3
"""Read the initial episode collection of an Australian ABC Listen program."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.abc.net.au"
BASE = "https://" + HOST
PREFIX = "/listen/programs/"
OWNER = "Australian Broadcasting Corporation"
CREDIT = "© ABC. Personal, non-commercial use only."
NOTE = ("Initial program collection only. Times UTC. Listings may include other programs. "
        "Current production and audio availability unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def label(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Unreadable label")
    return " ".join(value.split())


def collection(page, path):
    if "</html>" not in page or re.findall(r'<link rel="canonical" href="([^"]+)"', page) != [BASE + path]:
        raise ValueError("Unrecognised program page")
    raw, = re.findall(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', page, re.S)
    data = json.loads(raw)["props"]["pageProps"]
    c = data["programCollectionPrepared"]
    if (data["productName"] != "listen" or data["webDistributionRestricted"] is not False
            or data["programTemplate"] != "audio" or c["programTemplate"] != "audio"
            or c["loadMoreUrl"] != path):
        raise ValueError("Unverified audio collection")
    paging, items = c["pagination"], c["items"]
    size, total, offset = paging["size"], paging["total"], paging["offset"]
    if (not all(type(v) is int for v in (size, total, offset)) or offset != 0
            or not isinstance(items, list) or not 0 < len(items) == min(size, total)):
        raise ValueError("Empty or incomplete initial collection")
    return label(c["headingPrepared"]), items, total


def episode(item, counts, now):
    key, path = item["cardId"], item["articleLink"]
    media = item["cardMediaIndicatorPrepared"]
    if (not re.fullmatch(r"[0-9]+", key) or counts[key] != 1 or item["docType"] != "audioepisode"
            or item["contentUri"] != "coremedia://audioepisode/" + key or media["icon"] != "audio"):
        raise ValueError("Unconfirmed or duplicate episode")
    # Keep ABC's percent-encoded spelling and allow cross-listed episodes.
    if not re.fullmatch(r"/listen/programs/[a-z0-9-]+/[\w-]+/" + key, unquote(path, errors="strict")):
        raise ValueError("Unverified episode link")
    stamp = label(item["cardAttributionPrepared"]["publishedDate"])
    # fromisoformat accepts arbitrary separators and normalises offset minutes.
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?"
                        r"(?:Z|[+-](?:(?:0\d|1[0-3]):[0-5]\d|14:00))", stamp, re.ASCII):
        raise ValueError("Invalid publication timestamp")
    published = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if published.tzinfo is None or published > now:
        raise ValueError("Unconfirmed publication date")
    duration = media.get("duration")
    if duration is False or duration is None:
        duration = None
    elif type(duration) is not int or duration < 1:
        raise ValueError("Unexpected duration")
    return dict(title=label(item["cardTitle"]), url=BASE + path, duration_seconds=duration,
                published_utc=published.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"))


def parse(page, path, now):
    heading, items, total = collection(page, path)
    counts = Counter(i["cardId"] for i in items if isinstance(i, dict) and isinstance(i.get("cardId"), str))
    rows, skipped = [], []
    for pos, item in enumerate(items, 1):
        try:
            rows.append(episode(item, counts, now))
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            skipped.append(f"Unverified episode at position {pos}")
    if not rows:
        raise ValueError("No verifiable episodes")
    latest = max(datetime.fromisoformat(r["published_utc"].replace("Z", "+00:00")) for r in rows)
    old = now - latest > timedelta(days=90)
    meta = provenance(BASE + path, OWNER, licence=CREDIT, latest_data=latest.isoformat().replace("+00:00", "Z"))
    meta.update(heading=heading, total=total, scanned=len(items), returned=len(rows), skipped=skipped,
                skipped_count=len(skipped), partial=bool(skipped or old or len(items) < total),
                paging_complete=len(items) == total, newest_over_90_days=old, note=NOTE)
    return result_envelope(rows, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("program", help="Program slug from the ABC Listen URL")
    parser.add_argument("--json", action="store_true")
    meta = provenance(BASE + "/listen", OWNER, licence=CREDIT)
    try:
        slug = parser.parse_args(argv).program
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,119}", slug):
            raise Invalid("Use the lowercase program slug after /listen/programs/")
        path = PREFIX + slug
        meta = provenance(BASE + path, OWNER, licence=CREDIT)
        page = nzfetch.fetch_text(BASE + path, allowed_hosts=[HOST], timeout=15, max_bytes=2_000_000)
        return parse(page, path, datetime.now(timezone.utc))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        if exc.limited:
            return error_envelope(4, "Source requested a wait", meta, retry_after=exc.retry_after)
        if exc.status == 404:
            return error_envelope(2, "Program page not found", meta)
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return error_envelope(6, "Cannot verify the initial ABC Listen audio collection", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(CREDIT, NOTE)
        print(m["heading"], m["returned"], "episodes,", m["scanned"], "scanned of", m["total"],
              "listed.", "Partial coverage." if m["partial"] else "", m["skipped_count"], "skipped.", *m["skipped"])
        if m["newest_over_90_days"]:
            print("Newest verified publication is over 90 days old.")
        for row in doc["results"]:
            duration = row["duration_seconds"]
            print(row["published_utc"], row["title"], f"{duration} s" if duration else "duration unknown",
                  row["url"], sep=" | ")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
