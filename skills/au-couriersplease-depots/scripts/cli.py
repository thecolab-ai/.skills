#!/usr/bin/env python3
"""Read the CouriersPlease Australia depot directory and regular hours."""
import unicodedata
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "CouriersPlease"
URL = "https://www.couriersplease.com.au/help-centre/depot-locations"
STATES = {"New South Wales": "NSW", "Victoria": "VIC", "Queensland": "QLD",
          "South Australia": "SA", "Western Australia": "WA", "Tasmania": "TAS",
          "Northern Territory": "NT", "Australian Capital Territory": "ACT"}
NOTICE = ("Regular hours as listed, assumed depot local time. Records can be years old. "
          "Current and holiday hours and parcel collection eligibility unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Invalid text in directory")
    return " ".join(value.split())


def parse(page, now):
    if "</html>" not in page:
        raise ValueError("Incomplete directory")
    empty_page.whole_list(page)
    raw, = re.findall(r'<script [^>]*id="__NUXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
    values = json.loads(raw)
    if not isinstance(values, list):
        raise ValueError("Missing depot data")
    # Nuxt lists each load error under "_errors", as an object that holds -1 for each load that went well.
    problems = values[values[0]["_errors"]]
    if isinstance(problems, list) and problems[0] == "ShallowReactive":
        problems = values[problems[1]]
    if not isinstance(problems, dict) or any(index != -1 for index in problems.values()):
        raise ValueError("The page data reports a load error")

    # Nuxt stores each value once. Fields and array elements point into this list.
    def get(index):
        if type(index) is not int or not 0 <= index < len(values):
            raise ValueError("Broken data reference")
        return values[index]

    meta_index, = [i for i, v in enumerate(values) if isinstance(v, dict) and "pagination" in v]
    group, = [v for v in values if isinstance(v, dict) and v.get("meta") == meta_index]
    refs = get(group["data"])
    pagination = get(values[meta_index]["pagination"])
    counts = [get(pagination[name]) for name in ("page", "pageCount", "total")]
    if (not isinstance(refs, list) or any(type(n) is not int for n in counts) or counts[2] != len(refs)
            or counts[0] != 1 or counts[1] != 1):
        raise ValueError("Incomplete depot listing")
    cards = re.findall(r'<a href="/help-centre/depot-locations/([^"]+)"[^>]*>([^<]+)</a></h4>'
                       r'<address[^>]*>(.*?)</address>', page, re.S)
    if len(cards) != len(refs) or page.count("<address") != len(refs):
        raise ValueError("Directory count mismatch")
    if not refs:
        raise ValueError("The directory lists no depots and does not say that there are none")
    rows = {}
    for ref in refs:
        entry = get(ref)

        def field(name):
            return clean(get(entry[name]))

        slug = field("slug")
        state = STATES[field("state")]
        stamp = field("updatedAt")
        if (not stamp.endswith("Z") or datetime.fromisoformat(stamp[:-1] + "+00:00") > now
                or slug in rows or not re.fullmatch("[a-z0-9-]+", slug)):
            raise ValueError("Invalid depot slug or update date")
        hours, days = field("openingHours"), field("workingDays")
        rows[slug] = dict(name=field("title"), address=field("address"), state=state,
                          opening_hours=None if hours == "." else hours,
                          working_days=None if days == "." else days,
                          updated_at=stamp, url=URL + "/" + slug)
    ordered = []
    for slug, title, address in cards:
        row = rows.pop(slug)
        if (row["name"] != clean(html.unescape(title))
                or row["address"] != clean(html.unescape(address.replace("<br>", " ")))):
            raise ValueError("Conflicting directory entries")
        ordered.append(row)
    return ordered


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="part of depot name or street address including suburb")
    parser.add_argument("--state", type=str.upper, choices=STATES.values())
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    term = plain(args.query)
    if args.query is not None and not term:
        raise InputError("Supply a non-empty search term")
    page = nzfetch.fetch_text(URL, allowed_hosts={"www.couriersplease.com.au"}, timeout=14, max_bytes=1_000_000, same_page=True)
    now = datetime.now(timezone.utc)
    records = parse(page, now)
    rows = [r for r in records if (not args.state or r["state"] == args.state)
            and (term in plain(r["name"]) or term in plain(r["address"]))]
    if not rows:
        raise InputError("No matching depot listed. Service availability unknown.")
    meta = provenance(URL, OWNER, latest_data=max((r["updated_at"] for r in rows), default="")[:10] or None,
                      retrieved_at=now.isoformat())
    meta.update(total=len(rows), returned=len(rows), listed_rows=len(records),
                paging_complete=True, warning=NOTICE)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        payload = run(argv)
    except (ValueError, LookupError, TypeError, RecursionError, nzfetch.FetchError) as exc:
        code, message = 6, "Cannot verify depot records, update dates or directory completeness"
        if isinstance(exc, InputError):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        payload = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{meta['total']} matching depots of {meta['listed_rows']}, unpaged. {meta['warning']}")
        for row in payload["results"]:
            print(row["name"], "|", row["address"], "|", row["working_days"] or "days unknown",
                  "|", row["opening_hours"] or "hours unknown", "| updated", row["updated_at"], row["url"])
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
