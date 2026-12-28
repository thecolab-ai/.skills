#!/usr/bin/env python3
"""Count ACT crashes reported through the AFP Crash Report Form for a calendar year."""
import html
import unicodedata
import argparse
import json
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.data.act.gov.au"
ID = "6jn4-m8rx"
SOURCE = f"https://{HOST}/Transport/ACT-Road-Crash-Data/{ID}"
OWNER = "Roads ACT, City and Environment Directorate"
BREAKDOWNS = ("road_condition", "weather_condition", "lighting_condition", "intersection", "midblock")
NOTE = ("Partial coverage. Counts are crashes reported via the AFP Crash Report Form only. "
        "Other reporting channels excluded. Locations are indicative. Annual review may change records. "
        "Severity is per crash. Casualty totals are unavailable. Missing groups are unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_json(url, max_bytes):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=max_bytes,
                                        expect_json=True, accept="application/json,*/*")
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested page or query")
    return json.loads(body.decode("utf-8"))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def resource(**params):
    time.sleep(1)  # Portal crawl delay
    query = urlencode({"$" + k: v for k, v in params.items()})
    rows = fetch_json(f"https://{HOST}/resource/{ID}.json?{query}", 4_000_000)
    if not isinstance(rows, list):
        raise ValueError("empty or changed data response")
    return rows


def place_key(text):
    """Match the register's two rural naming conventions without merging urban records."""
    name = plain(text)
    if name == "jerrabomberra (rurl)":
        name = "jerrabomberra (rural)"
    match = re.fullmatch(r"(.+) (?:rural|\(rural\))", name)
    return "rural " + match[1] if match else name


def summary(data, year, suburb, stats, *, exact_label=False):
    expected = int(stats["n"])
    if len(data) != expected or len(data) >= 10000:
        raise ValueError("truncated year or changed count")
    required = {"crash_id", "crash_date", "crash_severity"}
    for field, total in (("suburb_location", "located"), ("crash_type", "typed")):
        present = sum(isinstance(r, dict) and r.get(field) is not None for r in data)
        # Only a broken row lacking this field can explain a missing value.
        unreadable = sum(not isinstance(r, dict) or (field not in r and not required <= r.keys())
                         for r in data)
        if not present <= int(stats[total]) <= present + unreadable:
            raise ValueError("inconsistent suburb or crash type totals")
        if expected and not present:
            raise ValueError(f"missing {field} column")
    if not expected:
        return None, []

    normalize = plain if exact_label else place_key
    target = normalize(suburb)
    severity, types, labels = Counter(), Counter(), Counter()
    by_type = defaultdict(Counter)
    groups = {field: Counter() for field in BREAKDOWNS}
    skipped = []
    ids = Counter(r["crash_id"] for r in data if isinstance(r, dict) and isinstance(r.get("crash_id"), str))
    for index, row in enumerate(data, 1):
        if not isinstance(row, dict):
            skipped.append(f"row {index}")
            continue
        key = row.get("crash_id")
        valid_id = isinstance(key, str) and key.strip()
        try:
            when = datetime.strptime(row.get("crash_date"), "%Y-%m-%dT00:00:00.000")
        except (ValueError, TypeError):
            skipped.append(key if valid_id else f"row {index}")
            continue
        if when.year != year:
            raise ValueError("crash outside requested year")
        if not valid_id:
            skipped.append(f"row {index}")
            continue
        level = row.get("crash_severity")
        place, kind = row.get("suburb_location"), row.get("crash_type")
        attributes = [row.get(k) for k in ("suburb_location", "crash_type", *BREAKDOWNS)]
        if (ids[key] > 1 or level not in ("Fatal", "Injury", "Property damage only")
                or any(v is not None and (not isinstance(v, str) or not v.strip())
                       for v in attributes)):
            skipped.append(key)
            continue
        if target and normalize(place) != target:
            continue
        if target:
            labels[place] += 1
        severity[level] += 1
        types[kind] += 1
        by_type[kind][level] += 1
        for field in groups:
            groups[field][row.get(field) or "Not recorded"] += 1
    if not severity:
        if skipped:
            raise ValueError(f"cannot verify selection. Skipped {len(skipped)} records: {', '.join(skipped)}")
        raise Invalid("no records for that suburb or rural division in this year")
    breakdown = [dict(crash_type=k, crashes=n, by_severity=by_type[k]) for k, n in types.most_common()]
    result = dict(year=year, suburb=suburb, crashes=sum(severity.values()), by_severity=severity, by_type=breakdown)
    result.update({"by_" + field: counts for field, counts in groups.items()})
    if target:
        result["suburb_labels"] = labels
    return result, skipped


def lookup(args):
    exact_label = getattr(args, "exact_label", False)
    if exact_label and args.suburb is None:
        raise Invalid("--exact-label requires --suburb")
    if not re.fullmatch("20[0-9]{2}", args.year) or (args.suburb is not None and not plain(args.suburb)):
        raise Invalid("supply a four-digit year and a nonblank suburb if specified")
    year = int(args.year)
    view = fetch_json(f"https://{HOST}/api/views/{ID}.json", 500000)
    if not isinstance(view, dict) or any(k in view for k in ("error", "next", "nextPage", "nextRecord")):
        raise ValueError("Incomplete dataset metadata")
    match = re.search(r"within the ACT from (20[0-9]{2}) to (20[0-9]{2})", view["description"])
    if (view["id"] != ID or view["licenseId"] != "CC_40_BY" or view["attribution"] != OWNER or not match
            or "AFP Crash Report Form" not in view["description"] or type(view["rowsUpdatedAt"]) is not int):
        raise ValueError("changed dataset or coverage disclaimer")
    updated = datetime.fromtimestamp(view["rowsUpdatedAt"], timezone.utc)
    now = datetime.now(timezone.utc)
    if updated > now:
        raise ValueError(f"future register update {updated.date()}")
    stale = (now - updated).days > 400
    if not int(match[1]) <= year <= int(match[2]):
        raise Invalid(f"publisher's stated coverage is {match[1]} to {match[2]}")
    columns = {c["fieldName"] for c in view["columns"]}
    fields = "crash_id,crash_date,suburb_location,crash_type,crash_severity," + ",".join(BREAKDOWNS)
    if not set(fields.split(",")) <= columns:
        raise ValueError("missing crash column")
    where = f"crash_date >= '{year}-01-01' and crash_date < '{year+1}-01-01'"
    stats, = resource(select="count(*) as n,count(suburb_location) as located,count(crash_type) as typed", where=where)
    rows = resource(select=fields, where=where, order="crash_id", limit=10000)
    if not isinstance(stats, dict) or set(stats) != {"n", "located", "typed"}:
        raise ValueError("Unexpected crash summary")
    if any(not re.fullmatch(r"0|[1-9][0-9]*", str(value)) for value in stats.values()):
        raise ValueError("Expected whole-number counts")
    row, skipped = summary(rows, year, args.suburb.strip() if args.suburb else None, stats,
                           exact_label=exact_label)
    missing = len(rows) - int(stats["located"])
    meta = provenance(SOURCE, OWNER, licence="CC BY 4.0", latest_data=updated.isoformat())
    meta.update(year_records=len(rows), year_missing_suburb=missing, paging_complete=True, partial=True,
                stated_years=[int(match[1]), int(match[2])], warning=("Register over 400 days old. " if stale else "") + NOTE)
    if skipped:
        meta.update(skipped=len(skipped), skipped_ids=skipped)
        meta["warning"] += f" Skipped {len(skipped)} year records: {', '.join(skipped)}."
    if not rows:
        meta["warning"] += " None listed this year. Actual crash numbers unknown."
        return result_envelope([], meta)
    return result_envelope([row], meta)


def display(result):
    if not result["results"]:
        meta = result["meta"]
        print(meta["warning"], SOURCE, "updated", meta["latest_data"], "retrieved", meta["retrieved_at"])
        return
    row, = result["results"]
    meta = result["meta"]
    print(meta["warning"])
    print(row["year"], row["suburb"] or "ACT", "|", row["crashes"], "of", meta["year_records"],
          "records, all pages | unknown suburb across ACT", meta["year_missing_suburb"])
    if "suburb_labels" in row:
        print("Source labels", dict(row["suburb_labels"]))
    for field in BREAKDOWNS:
        print(field.replace("_", " ").capitalize(), dict(row["by_" + field]))
    print("By severity", dict(row["by_severity"]))
    for item in row["by_type"]:
        print(item["crash_type"] or "unknown type", item["crashes"], dict(item["by_severity"]))
    print(OWNER, "| CC BY 4.0 | updated", meta["latest_data"], "| retrieved", meta["retrieved_at"], SOURCE)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year")
    parser.add_argument("--suburb", help="suburb or rural division, e.g. Belconnen rural")
    parser.add_argument("--exact-label", action="store_true", help="match one --suburb label without rural aliases")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        data = lookup(parser.parse_args(argv))
        if "--json" in argv:
            print(json.dumps(data, ensure_ascii=False))
        else:
            display(data)
        return 0
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code, message, retry = 4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, OverflowError, OSError) as exc:
        code, message = 6, f"cannot verify crash register: {exc}"
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(SOURCE, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
