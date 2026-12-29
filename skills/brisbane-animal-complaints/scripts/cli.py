#!/usr/bin/env python3
"""Read quarterly animal complaints recorded by Brisbane City Council."""
import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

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


def quarter_key(value):
    return plain(value).replace(" ", "-")


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--suburb", help="Exact suburb, case insensitive. Default all Brisbane records")
    p.add_argument("--quarter", type=quarter_key,
                   help="YYYY-Q1 to YYYY-Q4, default latest published")
    p.add_argument("--nature", help="Exact category nature, e.g. Attack by Dog")
    p.add_argument("--type", help="Exact category type, e.g. Unregistered dog")
    p.add_argument("--reporting-level", help="Exact processing label, e.g. Dog off-leash")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    for field in ("suburb", "nature", "type", "reporting_level"):
        value = getattr(args, field)
        if value is not None and not plain(value):
            p.error(f"Supply a non-empty {field.replace('_', ' ')}")
    if args.quarter is not None and not re.fullmatch(r"\d{4}-q[1-4]", args.quarter):
        p.error("Supply a quarter as YYYY-Q1 through YYYY-Q4")
    return args


def quarter_counts(grouped, expected, now):
    if not isinstance(grouped, dict) or set(grouped) != {"total_count", "results"}:
        raise ValueError("Expected an unpaged quarter catalogue")
    counts = {}
    for row in grouped["results"]:
        q, n = row["quarter"], row["reports"]
        if not re.fullmatch(r"\d{4}-q[1-4]", q) or q in counts or type(n) is not int or n < 1:
            raise ValueError("Invalid or duplicate quarter")
        counts[q] = n
    if (not isinstance(grouped["results"], list) or type(grouped["total_count"]) is not int
            or type(expected) is not int or len(counts) != grouped["total_count"] or sum(counts.values()) != expected):
        raise ValueError("Incomplete catalogue of quarters")
    if not counts:
        return {}, 0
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


def summarise(rows, quarter, expected, filters):
    if not isinstance(rows, list) or len(rows) != expected:
        raise ValueError("Incomplete quarter export")
    indices = Counter(r["quarter_index"] for r in rows
                      if isinstance(r, dict) and isinstance(r.get("quarter_index"), str))
    wanted = {field: plain(value) for field, value in filters.items()}
    groups = Counter()
    unknown = 0
    skipped = []
    for pos, row in enumerate(rows, 1):
        key = row.get("quarter_index") if isinstance(row, dict) else None
        name = f"row {pos}"
        period = row.get("quarter") if isinstance(row, dict) else None
        # A different valid quarter is evidence that the source ignored the query.
        if period != quarter and isinstance(period, str):
            candidate = quarter_key(period)
            if candidate != quarter and re.fullmatch(r"\d{4}-q[1-4]", candidate):
                raise ValueError("Unexpected quarter in export")
        try:
            if not isinstance(key, str) or not re.fullmatch(r"[0-9]+", key):
                raise ValueError("invalid complaint index")
            name += f" (index {key})"
            if indices[key] > 1:
                raise ValueError("duplicate complaint index")
            if period != quarter:
                raise ValueError("missing or malformed quarter")
            fields = {k: label(row[k]) for k in ("location_suburb", "category_nature",
                                                 "category_type", "category_reporting_level")}
            if not fields["category_nature"] or not fields["category_type"]:
                raise ValueError("missing complaint nature or type")
        except (KeyError, ValueError) as exc:
            skipped.append(f"{name}: {exc}")
            continue
        unknown += fields["location_suburb"] is None
        if all(plain(fields[k]) == v for k, v in wanted.items()):
            group = fields["category_nature"], fields["category_type"], fields["category_reporting_level"]
            groups[group] += 1
    if not groups:
        if skipped:
            raise ValueError(f"No verified match in partial export. Skipped {len(skipped)}: {skipped}")
        raise InvalidInput("No reports matched the exact filters in the selected quarter. Check spelling.")
    results = [dict(category_nature=a, category_type=b, category_reporting_level=c, reports=n)
               for (a, b, c), n in groups.most_common()]
    return results, unknown, skipped


def request_key(url):
    parts = urlsplit(url)
    return (parts.scheme, parts.netloc.lower(), parts.path.rstrip("/"),
            sorted(parse_qsl(parts.query, keep_blank_values=True, errors="strict")))


def fetch_json(url):
    body, _, final = nzfetch.fetch_bytes(url, timeout=10, allowed_hosts=[HOST], max_bytes=3_000_000,
                                         accept="application/json,*/*", expect_json=True)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed endpoint or query parameters")
    return json.loads(body.decode("utf-8"))


def lookup(args, meta):
    dataset = fetch_json(DATASET)
    if dataset["dataset_id"] != "animal-related-complaints" or dataset["data_visible"] is not True:
        raise ValueError("Wrong or unavailable complaint dataset")
    info = dataset["metas"]["default"]
    now = datetime.now(timezone.utc)
    updated = datetime.fromisoformat(info["data_processed"].replace("Z", "+00:00"))
    if updated.tzinfo is None or updated > now:
        raise ValueError("Council processing date stale or invalid")
    counts, age = quarter_counts(fetch_json(COUNTS), info["records_count"],
                                  now.astimezone(timezone(timedelta(hours=10))))
    filters = {field: value.strip() for field, value in (
        ("location_suburb", args.suburb), ("category_nature", args.nature),
        ("category_type", args.type), ("category_reporting_level", args.reporting_level)
    ) if value is not None}
    meta["filters"] = filters
    if not counts:
        meta.update(quarter=args.quarter, suburb=args.suburb, matched_reports=0,
                    processed=info["data_processed"], paging_finished=True, groups=0,
                    warning="None listed. Actual complaint numbers unknown.")
        return result_envelope([], meta)
    q = args.quarter or max(counts)
    if q not in counts:
        raise InvalidInput(f"Unavailable quarter. Published range {min(counts)} to {max(counts)}")
    url = DATASET + "/exports/json?" + urlencode({"where": f'quarter="{q}"'})
    meta.update(source_url=url, latest_data=max(counts), quarter=q, processed=info["data_processed"])
    rows, unknown, skipped = summarise(fetch_json(url), q, counts[q], filters)
    meta.update(retrieved_at=provenance(url, "Brisbane City Council")["retrieved_at"],
                suburb=args.suburb.strip() if args.suburb else None, quarter_reports=counts[q],
                reports_without_suburb=unknown, matched_reports=sum(r["reports"] for r in rows),
                groups=len(rows), paging_finished=True, warning=NOTICE,
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
    if skipped:
        meta["warning"] += (f" Partial export. Skipped {len(skipped)} rows. Matched and unknown-suburb "
                            "counts cover readable rows only.")
    if age > 2 or now - updated > timedelta(days=150):
        meta["warning"] += " Stale complaint data. Recent reports may be missing."
    return result_envelope(rows, meta)


def display(out):
    m = out["meta"]
    if not out["results"]:
        print(m["warning"], m["source_url"], "processed", m["processed"], "retrieved", m["retrieved_at"])
        return
    print(f"Brisbane City Council | {m['quarter']} | {m['suburb'] or 'All records'} | "
          f"{m['matched_reports']} of {m['quarter_reports']} reports, {m['groups']} groups")
    for field, value in m["filters"].items():
        if field != "location_suburb":
            print(field.removeprefix("category_").replace("_", " ").capitalize(), "|", value)
    print(f"Quarter records without suburb {m['reports_without_suburb']}. {m['warning']}")
    for item in m["skipped"]:
        print("Skipped", item)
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
