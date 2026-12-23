#!/usr/bin/env python3
"""Read NSW lift and escalator notices for personal trip planning."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "transportnsw.info"
PAGE = f"https://{HOST}/alerts"
QUERY = """query InfraAlertsQuery {
  widgets {
    infraAlerts {
      id type subtitle content announcementType url
      stops { id name }
      timestamps { lastModification validity { from to } }
    }
  }
}"""
URL = f"https://{HOST}/api/graphql?" + urlencode({"operationName": "InfraAlertsQuery", "query": QUERY})
ZONE = "Australia/Sydney"
LICENCE = "© Transport for NSW. Personal trip planning only. No commercial use."
NOTE = ("Published notices only. Validity dates do not guarantee reopening. "
        "No notice cannot establish lift or escalator availability.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(raw):
    if not isinstance(raw, str):
        raise ValueError("Missing text")
    if re.search(r"<(?!/?(?:div|p|br|strong|em|b|li|ul)\b)[A-Za-z/]", raw, re.I):
        raise ValueError("Unexpected notice markup")
    raw = re.sub(r"</?(?:div|p|br|li|ul)\b[^>]*>", "\n", raw, flags=re.I)
    raw = html.unescape(re.sub(r"</?(?:strong|em|b)\b[^>]*>", "", raw, flags=re.I))
    lines = [" ".join(line.split()) for line in raw.splitlines()]
    result = "\n".join(line for line in lines if line)
    if not result or "\ufffd" in result:
        raise ValueError("Missing or unreadable text")
    return result


def timestamp(raw):
    # fromisoformat normalises invalid offsets such as +00:60 to +01:00.
    if not isinstance(raw, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?"
        r"(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", raw
    ):
        raise ValueError("Missing or invalid timestamp or UTC offset")
    parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return parsed.astimezone(timezone.utc)


def notice(row, zone, now):
    key = row["id"]
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", key) or row["type"] != "infrastructure":
        raise ValueError("Unexpected notice type or ID")
    if row["url"] != PAGE + "/details#/" + key:
        raise ValueError("Unexpected notice link")
    stops = [dict(id=plain(stop["id"]), name=plain(stop["name"])) for stop in row["stops"]]
    if not stops:
        raise ValueError("No verifiable stops")
    updated = timestamp(row["timestamps"]["lastModification"])
    if updated > now:
        raise ValueError("Future modification time")
    periods = []
    for period in row["timestamps"]["validity"]:
        start, end = timestamp(period["from"]), timestamp(period["to"])
        if start >= end:
            raise ValueError("Reversed validity range")
        periods.append(dict(start=start.astimezone(zone).isoformat(),
                            end=None if end.year >= 2500 else end.astimezone(zone).isoformat(),
                            source_end=period["to"], ended_at_retrieval=end <= now))
    if not periods:
        raise ValueError("Missing validity periods")
    return dict(id=key, title=plain(row["subtitle"]), details=plain(row["content"]),
                stops=stops, modified=updated.astimezone(zone).isoformat(), validity=periods, url=row["url"])


def parse(payload, term, meta, now):
    if not isinstance(payload, dict) or payload.get("errors"):
        raise ValueError("Incomplete infrastructure query")
    try:
        feed = payload["data"]["widgets"]["infraAlerts"]
    except (TypeError, KeyError):
        raise ValueError("Unexpected infrastructure response")
    if not isinstance(feed, list):
        raise ValueError("Missing infrastructure list")
    if not feed:
        return error_envelope(5, "Empty infrastructure feed. Notice coverage and equipment availability unknown.", meta)
    zone = ZoneInfo(ZONE)
    results, skipped, seen = [], [], set()
    # Resolve ID conflicts before filtering. The order can change between requests.
    originals, conflicts = {}, set()
    for row in feed:
        if isinstance(row, dict) and isinstance(row.get("id"), str):
            key = row["id"]
            if originals.setdefault(key, row) != row:
                conflicts.add(key)
    other = 0
    for i, row in enumerate(feed, 1):
        try:
            if not isinstance(row, dict):
                raise ValueError("Malformed notice")
            if row.get("id") in conflicts:
                raise ValueError("Conflicting copies of notice ID")
            category = plain(row.get("announcementType"))
            if category != "liftsEscalators":
                other += 1
                continue
            entry = notice(row, zone, now)
            if entry["id"] in seen:
                raise ValueError("Duplicate notice")
            seen.add(entry["id"])
            if not term or any(term == s["id"] or term.casefold() in s["name"].casefold() for s in entry["stops"]):
                results.append(entry)
        except (KeyError, ValueError, TypeError, OverflowError) as exc:
            code = row.get("id") if isinstance(row, dict) else None
            skipped.append(f"row {i} {code or ''}: {exc}")
    meta.update(total=len(feed), other_types=other, returned=len(results), partial=bool(skipped),
                skipped=skipped, skipped_count=len(skipped), paging_complete=True,
                stop=term, time_zone=ZONE, note=NOTE)
    if not results and skipped:
        raise ValueError("Partial listing. Matching notices and equipment availability unknown.")
    if not seen:
        raise ValueError("No verifiable lift or escalator notices. Check the source.")
    if not results:
        raise Invalid("No matching notices in the index. Equipment availability unknown.")
    meta["latest_data"] = max((timestamp(r["modified"]) for r in results)).astimezone(zone).isoformat()
    return result_envelope(results, meta)


def run(argv):
    meta = provenance(PAGE, "Transport for NSW", licence=LICENCE)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--stop", help="Stop name fragment or exact stop ID")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.stop is not None and not 2 <= len(args.stop.strip()) <= 100:
            raise Invalid("Enter 2 to 100 characters of a stop name or an exact ID")
        # The source intermittently serves an empty list between full responses.
        for _ in range(2):
            data = nzfetch.fetch_json(URL, headers={"Content-Type": "application/json"},
                                      allowed_hosts={HOST}, timeout=12, max_bytes=1_000_000)
            if data != {"data": {"widgets": {"infraAlerts": []}}}:
                break
        now = datetime.now(timezone.utc)
        meta = provenance(PAGE, "Transport for NSW", licence=LICENCE, retrieved_at=now.isoformat())
        return parse(data, args.stop.strip() if args.stop else None, meta, now)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, f"Missing system time zone data for {ZONE}", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main(argv):
    doc = run(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], file=sys.stderr)
        for issue in m.get("skipped", []):
            print("Skipped", issue, file=sys.stderr)
    else:
        print(LICENCE, PAGE, "retrieved", m["retrieved_at"])
        print(m["returned"], "matches of", m["total"], "infrastructure notices.", NOTE)
        for issue in m["skipped"]:
            print("Partial. Skipped", issue)
        for row in doc["results"]:
            print(row["title"], row["url"], "updated", row["modified"])
            for stop in row["stops"]:
                print(stop["name"], stop["id"])
            for period in row["validity"]:
                print(period["start"], "to", period["end"] or "end unknown",
                      "(ended)" if period["ended_at_retrieval"] else "")
            print(row["details"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
