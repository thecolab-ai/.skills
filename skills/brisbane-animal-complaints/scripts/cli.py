#!/usr/bin/env python3
"""Read quarterly animal complaints recorded by Brisbane City Council."""
import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch  # noqa: E402

HOST = "data.brisbane.qld.gov.au"
DATASET = f"https://{HOST}/api/explore/v2.1/catalog/datasets/animal-related-complaints"
COUNTS = DATASET + "/records?" + urlencode({
    "group_by": "quarter", "select": "quarter,count(*) as reports", "limit": 100,
})
NOTICE = ("Complaint records, not verified incidents. Nature and type are initial descriptions. "
          "Reporting level relates to processing. Null means unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--suburb", help="Exact suburb, case insensitive. Default all Brisbane records")
    p.add_argument("--quarter", type=str.lower, help="YYYY-Q1 to YYYY-Q4, default latest published")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if args.suburb is not None and not plain(args.suburb):
        p.error("Supply a non-empty suburb")
    if args.quarter is not None and not re.fullmatch(r"\d{4}-q[1-4]", args.quarter):
        p.error("Supply a quarter as YYYY-Q1 through YYYY-Q4")
    return args


def quarter_counts(grouped, expected, now):
    counts = {}
    for row in grouped["results"]:
        q, n = row["quarter"], row["reports"]
        if not re.fullmatch(r"\d{4}-q[1-4]", q) or q in counts or type(n) is not int or n < 1:
            raise ValueError("Invalid or duplicate quarter")
        counts[q] = n
    if not counts or len(counts) != grouped["total_count"] or sum(counts.values()) != expected:
        raise ValueError("Incomplete catalogue of quarters")
    latest = max(counts)
    age = (now.year - int(latest[:4]))*4 + (now.month-1)//3 + 1 - int(latest[-1])
    if age < 0:
        raise ValueError("Stale or future latest quarter")
    return counts, age


def label(value):
    if value is None:
        return None
    if not isinstance(value, str) or "\ufffd" in value:
        raise ValueError("Malformed complaint field")
    return None if value.strip().upper() in ("", "NULL") else value.strip()


def summarise(rows, quarter, expected, suburb):
    if not isinstance(rows, list) or len(rows) != expected:
        raise ValueError("Incomplete quarter export")
    seen = set()
    groups = Counter()
    unknown = 0
    for row in rows:
        key = row["quarter_index"]
        if row["quarter"] != quarter or not isinstance(key, str) or not key.isdigit() or key in seen:
            raise ValueError("Unexpected quarter or duplicate complaint index")
        seen.add(key)
        place = label(row["location_suburb"])
        nature = label(row["category_nature"])
        kind = label(row["category_type"])
        level = label(row["category_reporting_level"])
        if not nature or not kind:
            raise ValueError("Missing complaint nature or type")
        unknown += place is None
        if suburb is None or (place and plain(place) == plain(suburb)):
            groups[nature, kind, level] += 1
    if not groups:
        raise InvalidInput("No reports matched that exact suburb in the selected quarter. Check spelling.")
    results = [dict(category_nature=a, category_type=b, category_reporting_level=c, reports=n)
               for (a, b, c), n in groups.most_common()]
    return results, unknown


def lookup(args, meta):
    opts = dict(allowed_hosts=[HOST], timeout=10, max_bytes=3000000)
    info = nzfetch.fetch_json(DATASET, **opts)["metas"]["default"]
    now = datetime.now(timezone.utc)
    updated = datetime.fromisoformat(info["data_processed"].replace("Z", "+00:00"))
    if updated.tzinfo is None or updated > now:
        raise ValueError("Council processing date stale or invalid")
    counts, age = quarter_counts(nzfetch.fetch_json(COUNTS, **opts), info["records_count"],
                            now.astimezone(timezone(timedelta(hours=10))))
    q = args.quarter or max(counts)
    if q not in counts:
        raise InvalidInput(f"Unavailable quarter. Published range {min(counts)} to {max(counts)}")
    url = DATASET + "/exports/json?" + urlencode({"where": f'quarter="{q}"'})
    meta.update(source_url=url, latest_data=max(counts), quarter=q, processed=info["data_processed"])
    rows, unknown = summarise(nzfetch.fetch_json(url, **opts), q, counts[q], args.suburb)
    meta.update(retrieved_at=provenance(url, "Brisbane City Council")["retrieved_at"],
                suburb=args.suburb.strip() if args.suburb else None, quarter_reports=counts[q],
                reports_without_suburb=unknown, matched_reports=sum(r["reports"] for r in rows),
                groups=len(rows), paging_finished=True, warning=NOTICE)
    if age > 2 or now - updated > timedelta(days=150):
        meta["warning"] += " Stale complaint data. Recent reports may be missing."
    return result_envelope(rows, meta)


def display(out):
    m = out["meta"]
    print(f"Brisbane City Council | {m['quarter']} | {m['suburb'] or 'All records'} | "
          f"{m['matched_reports']} of {m['quarter_reports']} reports, {m['groups']} groups")
    print(f"Quarter records without suburb {m['reports_without_suburb']}. {m['warning']}")
    print("Reports | Nature | Type | Reporting level")
    for r in out["results"]:
        print(r["reports"], r["category_nature"], r["category_type"],
              r["category_reporting_level"] or "unknown", sep=" | ")
    print(f"Processed {m['processed']} | retrieved {m['retrieved_at']}\n{m['source_url']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    meta = provenance(DATASET, "Brisbane City Council", licence="CC BY 4.0")
    try:
        out = lookup(arguments(argv), meta)
    except InvalidInput as exc:
        out = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        out = error_envelope(code, f"Council request failed: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        out = error_envelope(6, f"Invalid animal complaint data: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif "error" in out:
        print(out["error"]["message"], file=sys.stderr)
    else:
        display(out)
    return out.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
