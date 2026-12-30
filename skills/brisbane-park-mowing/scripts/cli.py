#!/usr/bin/env python3
"""Look up Brisbane City Council park grass cutting records."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.brisbane.qld.gov.au"
OWNER = "Brisbane City Council"
URL = f"https://{HOST}/api/explore/v2.1/catalog/datasets/work-schedules-grass-cutting"
FIELDS = ("locationofgrasscutting,park_name,park_number,suburb,dateofcut,nextcutdate,partialcut,"
          "workplannedorunplanned,reasonforunplannedwork,safetyissues,siteissues,"
          "percentserviced,scheduledstartdate,scheduledenddate,uploaded_to_open_data_at")
NOTICE = ("Service records include unsuccessful visits. Next-cut dates and scheduled windows can "
          "differ, repeat or have passed. Plans can change. Null means unknown.")


def fetch_json(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **options)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != requested.scheme or actual.netloc.lower() != requested.netloc.lower()
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested source or query")
    return json.loads(body.decode("utf-8"))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class OutsideQuery(ValueError):
    """A valid row outside the requested filters means we cannot trust this page."""


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def literal(value):
    # Keep punctuation used in council equality filters while folding typography.
    value = unicodedata.normalize("NFKD", value)
    value = "".join(c for c in value if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    value = re.sub(r"[\u2010-\u2015\u2212]", "-", value)
    value = re.sub(r"[\u2018\u2019\u02bc]", "'", value)
    return " ".join(value.strip(" ‘“”’'").upper().split())


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    group = p.add_mutually_exclusive_group(required=True)
    for name in ("park", "number", "suburb"):
        group.add_argument("--" + name, type=literal,
                           help="exact council " + name)
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if not 1 <= args.limit <= 100 or not 0 <= args.offset <= 10000 - args.limit:
        p.error("limit must be 1–100 with a nonnegative offset and sum at most 10000")
    term = args.park or args.number or args.suburb
    if (not term or not any(c.isalnum() for c in term) or len(term) > 160
            or any(not c.isalnum() and c not in " &'.,()/-" for c in term)):
        p.error("supply a park name, number or suburb without query operators")
    args.columns = ["park_name", "locationofgrasscutting"] if args.park else ["park_number" if args.number else "suburb"]
    if args.suburb:
        term = plain(term).upper()
        if term == "MOUNT COOT THA":
            term = "MOUNT COOT-THA"
    args.term = term
    return args


def day(value):
    if value is not None and date.fromisoformat(value).isoformat() != value:
        raise ValueError("invalid work date")
    return value


def record(raw, args, today):
    for key in ("park_name", "park_number", "suburb", "locationofgrasscutting", "partialcut"):
        text = raw[key]
        if text is None and key in ("park_name", "park_number"):
            continue
        if not isinstance(text, str) or not text.strip() or "\ufffd" in text:
            raise ValueError("invalid park or service field")
    if not any(plain(raw[k]) == plain(args.term) for k in args.columns):
        raise OutsideQuery("unexpected record outside query")
    stamp = datetime.fromisoformat(raw["uploaded_to_open_data_at"].replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp.astimezone(BRISBANE).date() > today:
        raise ValueError("missing timezone or future upload")
    visit = day(raw["dateofcut"])
    start, end = day(raw["scheduledstartdate"]), day(raw["scheduledenddate"])
    percent = raw["percentserviced"]
    if not visit or visit > today.isoformat() or start and end and start > end:
        raise ValueError("inconsistent service dates")
    if percent is not None and (type(percent) is not int or not 0 <= percent <= 100):
        raise ValueError("invalid percent serviced")
    for key in ("workplannedorunplanned", "reasonforunplannedwork"):
        if raw.get(key) is not None and not isinstance(raw[key], str):
            raise ValueError(f"invalid {key}")
    for key in ("safetyissues", "siteissues"):
        issues = raw.get(key)
        if issues is not None and (not isinstance(issues, list) or not all(isinstance(v, str) for v in issues)):
            raise ValueError(f"invalid {key}")
    return dict(park=raw["park_name"], number=raw["park_number"], location=raw["locationofgrasscutting"],
                suburb=raw["suburb"], service_date=visit, service=raw["partialcut"], percent_serviced=percent,
                work_status=raw.get("workplannedorunplanned"), unplanned_reason=raw.get("reasonforunplannedwork"),
                safety_issues=raw.get("safetyissues"), site_issues=raw.get("siteissues"),
                next_cut=day(raw["nextcutdate"]), scheduled_start=start, scheduled_end=end,
                uploaded_at=stamp.astimezone(timezone.utc).isoformat())


BRISBANE = timezone(timedelta(hours=10))


def parse(data, args, today):
    total, rows = data["total_count"], data["results"]
    if set(data) != {"total_count", "results"}:
        raise ValueError("Unrecognised council response")
    if type(total) is not int or total < 0 or not isinstance(rows, list) or len(rows) != min(args.limit, max(0, total - args.offset)):
        raise ValueError("incomplete mowing page")
    if not rows and args.offset:
        raise InvalidInput("offset outside results")
    results, skipped = [], []
    for i, row in enumerate(rows, args.offset + 1):
        try:
            results.append(record(row, args, today))
        except OutsideQuery:
            raise
        except (KeyError, TypeError, AttributeError, ValueError, OverflowError) as exc:
            label = (row.get("locationofgrasscutting") or row.get("park_name") or row.get("park_number")
                     if isinstance(row, dict) else None)
            name = label if isinstance(label, str) and label.strip() else "unnamed"
            skipped.append(f"row {i} ({name}) - {exc}")
    if skipped and not results:
        raise ValueError(f"Skipped {len(skipped)} invalid records: " + " | ".join(skipped))
    if any(a["service_date"] < b["service_date"] for a, b in zip(results, results[1:])):
        raise ValueError("unexpected record order")
    return results, total, skipped


def park_spellings(term):
    # An exact miss can be an apostrophe, hyphen or doubled space in the source.
    # Resolve against the distinct council spellings before requesting a page.
    columns = "park_name,locationofgrasscutting"
    url = URL + "/exports/json?" + urlencode(dict(group_by=columns, select=columns))
    pairs = fetch_json(url, allowed_hosts=[HOST], timeout=16, max_bytes=500_000)
    if not isinstance(pairs, list) or not pairs:
        raise ValueError("invalid park index")
    spellings, skipped = set(), []
    target = plain(term)
    for i, pair in enumerate(pairs, 1):
        if not isinstance(pair, dict):
            pair = {}
        name, location = pair.get("park_name"), pair.get("locationofgrasscutting")
        values = [location] if name is None else [location, name]
        if ("park_name" not in pair or any(not isinstance(v, str) or not v.strip()
                                           or not v.isprintable() or '"' in v or "\\" in v for v in values)):
            label = next((v for v in values if isinstance(v, str) and v.strip()), "unnamed")
            skipped.append(f"park index row {i} ({label})")
            continue
        spellings.update(v for v in values if plain(v) == target)
    if skipped and not spellings:
        raise ValueError(f"Skipped {len(skipped)} invalid records: " + " | ".join(skipped))
    if term in spellings:
        raise ValueError("park index disagrees with empty records page")
    return sorted(spellings), skipped


def display(rows, meta):
    print(f"{OWNER} | {meta['source_url']}\nRetrieved {meta['retrieved_at']} | {meta['warning']}")
    print(f"Brisbane AEST | {len(rows)} of {meta['total_count']} rows | offset {meta['offset']} | "
          f"next offset {meta['next_offset'] if meta['next_offset'] is not None else 'end'}")
    for row in rows:
        r = {k: v if v is not None else "unknown" for k, v in row.items()}
        print(f"{r['service_date']} | {r['location']} ({r['number']}, {r['suburb']}) | "
              f"{r['service']} ({r['percent_serviced']}%) | next cut {r['next_cut']} | "
              f"scheduled {r['scheduled_start']} to {r['scheduled_end']} | uploaded {r['uploaded_at']}")
        print(f"  Work {r['work_status']} | unplanned reason {r['unplanned_reason']} | "
              f"site issues {', '.join(row['site_issues'] or []) or 'unknown'} | "
              f"safety issues {', '.join(row['safety_issues'] or []) or 'unknown'}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    url = URL
    try:
        args = arguments(argv)
        params = dict(select=FIELDS, where=" OR ".join(f'{k}="{args.term}"' for k in args.columns),
                      order_by="dateofcut desc,park_number,locationofgrasscutting,uploaded_to_open_data_at",
                      limit=args.limit, offset=args.offset)
        url += "/records?" + urlencode(params)
        data = fetch_json(url, allowed_hosts=[HOST], timeout=16, max_bytes=200_000)
        today = datetime.now(BRISBANE).date()
        index_skips = []
        if (args.park and " " in plain(args.term) and data == {"total_count": 0, "results": []}
                and type(data["total_count"]) is int):
            alternatives, index_skips = park_spellings(args.term)
            if alternatives:
                params["where"] = " OR ".join(f'{key}="{name}"' for name in alternatives for key in args.columns)
                url = URL + "/records?" + urlencode(params)
                data = fetch_json(url, allowed_hosts=[HOST], timeout=16, max_bytes=200_000)
                if data["total_count"] == 0:
                    raise ValueError("park index disagrees with empty records page")
        rows, total, skipped = parse(data, args, today)
        skipped.extend(index_skips)
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid mowing data: "}
        message = prefix.get(code, "") + str(exc)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    end = args.offset + len(data["results"])
    meta = provenance(url, OWNER, licence="CC BY 4.0", latest_data=max((r["uploaded_at"] for r in rows), default=None))
    meta.update(total_count=total, returned=len(rows), offset=args.offset, next_offset=end if end < total else None,
                paging_finished=end == total, partial=len(rows) < total, timezone="Australia/Brisbane", warning=NOTICE)
    if skipped:
        meta.update(skipped_count=len(skipped), skipped=skipped, partial=True)
        meta["warning"] += f" Skipped {len(skipped)} invalid records: " + " | ".join(skipped)
    if not rows:
        meta["warning"] += " None listed. Mowing schedule unknown."
    if any((today - datetime.fromisoformat(r["uploaded_at"]).astimezone(BRISBANE).date()).days > 7 for r in rows):
        meta["warning"] += " Stale uploads over seven days old. Current schedule unknown."
    if args.json:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
