#!/usr/bin/env python3
"""Read NSW public transport service notices for personal trip planning."""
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
QUERY = """query AlertsByModeQuery {
  widgets {
    alertsByMode {
      lines { id name operator routeNumber }
      id type subtitle content announcementType url
      stops { id name }
      timestamps { lastModification validity { from to } }
    }
  }
}"""
URL = f"https://{HOST}/api/graphql?" + urlencode({"operationName": "AlertsByModeQuery", "query": QUERY})
ZONE = "Australia/Sydney"
LICENCE = "© Transport for NSW. Personal trip planning only. No commercial use."
NOTE = ("Notices can be old. A search miss leaves service conditions unknown. "
        "Check each validity period and notice text. Display times use Sydney time.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(raw, optional=False):
    if raw is None and optional:
        return None
    if not isinstance(raw, str):
        raise ValueError("Missing text")
    if re.search(r"<(?!/?(?:div|p|br|strong|em|b|li|ul|a)\b)[A-Za-z/]", raw, re.I):
        raise ValueError("Unexpected notice markup")
    raw = re.sub(r"</?(?:div|p|br|li|ul)\b[^>]*>", "\n", raw, flags=re.I)
    raw = html.unescape(re.sub(r"</?(?:strong|em|b|a)\b[^>]*>", "", raw, flags=re.I))
    lines = [" ".join(line.split()) for line in raw.splitlines()]
    result = "\n".join(line for line in lines if line)
    if (not result and not optional) or "\ufffd" in result:
        raise ValueError("Missing or unreadable text")
    return result or None


def timestamp(raw):
    if not isinstance(raw, str) or "T" not in raw:
        raise ValueError("Missing timestamp")
    parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Timestamp without offset")
    return parsed.astimezone(timezone.utc)


def notice(row, zone, now):
    key = row["id"]
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", key) or row["type"] not in ("lineInfo", "stopInfo"):
        raise ValueError("Unexpected notice type or ID")
    if row["url"] != PAGE + "/details#/" + key:
        raise ValueError("Unexpected notice link")
    if not isinstance(row["lines"], list) or not isinstance(row["stops"], list):
        raise ValueError("Missing affected lines or stops")
    lines = [dict(id=plain(line["id"]), name=plain(line["name"]), operator=plain(line["operator"]),
                  route=plain(line["routeNumber"])) for line in row["lines"]]
    stops = [dict(id=plain(stop["id"]), name=plain(stop["name"])) for stop in row["stops"]]
    if not (stops or lines):
        raise ValueError("No verifiable stop or line")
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
    return dict(id=key, title=plain(row["subtitle"]), kind=plain(row["announcementType"]),
                details=plain(row["content"], optional=True), lines=lines,
                stops=stops, modified=updated.astimezone(zone).isoformat(), validity=periods, url=row["url"])


def matches(entry, route, text):
    if route and all(route.casefold() != l["route"].casefold() for l in entry["lines"]):
        return False
    fields = [entry["title"], entry["details"] or ""]
    fields.extend(l["name"] for l in entry["lines"])
    fields.extend(s["name"] for s in entry["stops"])
    return not text or any(text.casefold() in field.casefold() for field in fields)


def parse(payload, route, text, meta, now):
    if not isinstance(payload, dict) or payload.get("errors"):
        raise ValueError("Incomplete service alerts query")
    try:
        feed = payload["data"]["widgets"]["alertsByMode"]
    except (TypeError, KeyError):
        raise ValueError("Unexpected service alerts response")
    if not isinstance(feed, list):
        raise ValueError("Missing service alerts list")
    zone = ZoneInfo(ZONE)
    results, skipped, seen = [], [], set()
    other = 0
    for i, row in enumerate(feed, 1):
        try:
            if not isinstance(row, dict) or not isinstance(row.get("announcementType"), str):
                raise ValueError("Missing announcement type")
            if row.get("type") == "infrastructure":
                other += 1
                continue
            entry = notice(row, zone, now)
            if entry["id"] in seen:
                raise ValueError("Duplicate notice")
            seen.add(entry["id"])
            if matches(entry, route, text):
                results.append(entry)
        except (KeyError, ValueError, TypeError, OverflowError) as exc:
            code = row.get("id") if isinstance(row, dict) else None
            skipped.append(f"row {i} {code or ''}: {exc}")
    meta.update(total=len(feed), infrastructure_count=other, returned=len(results), partial=bool(skipped),
                skipped=skipped, skipped_count=len(skipped), paging_complete=True,
                route=route, text=text, time_zone=ZONE, note=NOTE)
    if not results and skipped:
        raise ValueError("Partial listing. Matching notices and service conditions unknown.")
    if not results:
        raise Invalid("No matching notices in the index. Service conditions unknown.")
    meta["latest_data"] = max(timestamp(r["modified"]) for r in results).astimezone(zone).isoformat()
    return result_envelope(results, meta)


def run(argv):
    meta = provenance(PAGE, "Transport for NSW", licence=LICENCE)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--route", help="Exact published route number or label, such as T1")
    parser.add_argument("--text", help="Part of a stop, line name or notice text")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        for value in (args.text, args.route):
            if value is not None and not 1 <= len(value.strip()) <= 100:
                raise Invalid("Supply a non-empty route or text of at most 100 characters")
        data = nzfetch.fetch_json(URL, headers={"Content-Type": "application/json"},
                                  allowed_hosts={HOST}, timeout=12, max_bytes=5_000_000)
        now = datetime.now(timezone.utc)
        meta = provenance(PAGE, "Transport for NSW", licence=LICENCE, retrieved_at=now.isoformat())
        return parse(data, args.route.strip() if args.route else None,
                     args.text.strip() if args.text else None, meta, now)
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
        print(m["returned"], "matches of", m["total"], "listed alerts, including equipment notices in total.", NOTE)
        for issue in m["skipped"]:
            print("Partial. Skipped", issue)
        for row in doc["results"]:
            print(row["title"], row["url"], "updated", row["modified"])
            print(row["kind"], "|", ", ".join(dict.fromkeys(l["name"] for l in row["lines"])))
            for stop in row["stops"]:
                print(stop["name"], stop["id"])
            for period in row["validity"]:
                print(period["start"], "to", period["end"] or "end unknown",
                      "(ended)" if period["ended_at_retrieval"] else "")
            print(row["details"] or "No additional details supplied")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
