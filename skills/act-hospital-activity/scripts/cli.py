#!/usr/bin/env python3
"""Read monthly ACT public hospital activity and overnight stays."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.data.act.gov.au"
ACTIVITY = "crxv-vjeh"
PERFORMANCE = "6bf8-craa"
LOCATIONS = {"act": "ACT", "canberra": "Canberra Hospital", "north": "North Canberra Hospital",
             "university": "University of Canberra Hospital"}
STAY = "Average length of stay for overnight patients"
CARE = ("All", "Acute", "Mental health", "Subacute and non-acute")
MATERNITY = {("Babies born", "All"), ("Caesarean Sections", "All")}
EXPECTED = {
    ACTIVITY: MATERNITY | {("Hospitalisations", g) for g in ("All", "Overnight", "Same-day")}
              | {("Overnight patient days", g) for g in CARE} | {("Total patient days", "All")},
    PERFORMANCE: {(STAY, g) for g in CARE},
}
TZ = "Australia/Sydney"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    return empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=2000000, same_page=True))


def read_table(dataset, now):
    base = f"https://{HOST}/resource/{dataset}.json"
    total, = fetch(base + "?$select=count(*),max(:updated_at)")
    time.sleep(1)
    url = base + "?$select=*,:updated_at&$limit=5001"
    rows = fetch(url)
    if not isinstance(rows, list) or len(rows) > 5000 or total["count"] != str(len(rows)):
        raise ValueError(f"{dataset} truncated or oversized")
    stamp = total.get("max_updated_at")
    if not rows:
        if stamp is not None:
            raise ValueError(f"{dataset} inconsistent update")
        return [], None, dict(source_url=url, total=0, portal_update=None, latest_data=None, stale=False)
    updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if updated.tzinfo is None or updated > now or not any(
            isinstance(r, dict) and r.get(":updated_at") == stamp for r in rows):
        raise ValueError(f"{dataset} inconsistent update")
    return rows, updated, dict(source_url=url, total=len(rows), portal_update=stamp)


def period_of(row, updated):
    label, year_text = row["time_period"].split()
    year, month = int(year_text), MONTHS.index(label) + 1
    period = datetime(year, month, 1).date()
    if period >= updated.astimezone(ZoneInfo(TZ)).date().replace(day=1):
        raise ValueError("unfinished reporting month")
    return period


def record(row, period, key, dataset, updated):
    location, measure, group = key
    start = period.year if period.month >= 7 else period.year - 1
    if row["financial_year"] != f"{start}-{(start+1)%100:02d}":
        raise ValueError("financial year mismatch")
    if datetime.fromisoformat(row[":updated_at"].replace("Z", "+00:00")) > updated:
        raise ValueError("inconsistent row timestamp")
    if location not in LOCATIONS.values() or (measure, group) not in EXPECTED[dataset]:
        raise ValueError("unexpected hospital, measure or group")
    if row["unit_of_measure"] != "Number":
        raise ValueError("unexpected unit")
    unit = "days" if measure == STAY else "patient days" if "patient days" in measure else "count"
    result = dict(location=location, measure=measure, group=group, dataset=dataset, unit=unit,
                  financial_year=row["financial_year"], unit_of_measure=row["unit_of_measure"])
    for field in ("monthly_outcome", "financial_year_to_date_outcome"):
        value = row[field]
        if measure == STAY and re.fullmatch(r"[0-9]{1,6}(?:[.][0-9]+)?", value):
            result[field] = float(value)
        elif measure != STAY and value == "<5":
            result[field] = value
        elif measure != STAY and re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+", value):
            result[field] = int(value.replace(",", ""))
        else:
            raise ValueError(f"invalid {field}")
    return result


def warning(dataset, index, row, reason):
    info = row if isinstance(row, dict) else {}
    return dict(dataset=dataset, row=index, location=info.get("location"), measure=info.get("measure_name"),
                period=info.get("time_period"), group=info.get("group_description"), reason=reason)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, default latest published month")
    parser.add_argument("--location", type=str.lower, choices=LOCATIONS, help="hospital or ACT total")
    parser.add_argument("--json", action="store_true")
    meta = provenance(f"https://{HOST}/d/{ACTIVITY}", "ACT Government",
                      licence="Australian Capital Territory. No dataset-specific licence stated.")
    try:
        args = parser.parse_args(argv)
        if args.month is not None and not re.fullmatch(r"[1-9][0-9]{3}-(0[1-9]|1[0-2])", args.month):
            raise Invalid("Use YYYY-MM")
        now = datetime.now(ZoneInfo(TZ))
        reports, sources, skipped, undated = {}, {}, [], False
        for dataset in EXPECTED:
            if sources:
                time.sleep(1)
            rows, updated, source = read_table(dataset, now)
            sources[dataset] = source
            if not rows:
                continue
            periods, positions = set(), {}
            for index, row in enumerate(rows, 1):
                try:
                    period = period_of(row, updated)
                    periods.add(period)
                    reports.setdefault(period, {})
                    key = row["location"], row["measure_name"], row["group_description"]
                    positions.setdefault((period, key), []).append(index)
                except (KeyError, AttributeError, ValueError, TypeError, OverflowError) as exc:
                    undated = True
                    skipped.append(warning(dataset, index, row, str(exc)))
            for (period, key), indices in positions.items():
                if len(indices) > 1:
                    for index in indices:
                        skipped.append(warning(dataset, index, rows[index-1], "duplicate, all values withheld"))
                    continue
                index, = indices
                row = rows[index-1]
                try:
                    reports[period][key] = record(row, period, key, dataset, updated)
                except (KeyError, AttributeError, ValueError, TypeError, OverflowError) as exc:
                    skipped.append(warning(dataset, index, row, str(exc)))
            if not periods:
                raise ValueError(f"{dataset} has no readable periods")
            latest = max(periods)
            source.update(latest_data=latest.strftime("%Y-%m"),
                          stale=(now.year-latest.year)*12 + now.month-latest.month > 3)
        if not reports:
            # The portal has served both tables with no rows at all while they were refreshed.
            raise ValueError("both tables are empty, which does not confirm that nothing was published")
        latest = max(reports)
        period = datetime.strptime(args.month, "%Y-%m").date() if args.month else latest
        if period not in reports:
            if undated:
                raise ValueError("requested month not found, and some rows have no readable month")
            if not all(source["total"] for source in sources.values()):
                raise ValueError("requested month not found, and one table is empty")
            raise Invalid(f"No published data for {args.month}. Latest {latest:%Y-%m}")
        results, missing = [], []
        for location in ([LOCATIONS[args.location]] if args.location else LOCATIONS.values()):
            for measures in EXPECTED.values():
                for measure, group in sorted(measures):
                    item = reports[period].get((location, measure, group))
                    if (measure, group) in MATERNITY and location == LOCATIONS["university"] and not item:
                        continue
                    if item:
                        results.append(item)
                    else:
                        missing.append(dict(location=location, measure=measure, group=group))
        stale = any(s["stale"] for s in sources.values())
        empty = [dataset for dataset, source in sources.items() if not source["total"]]
        meta.update(sources=sources, latest_data=latest.strftime("%Y-%m"),
                    report_month=period.strftime("%Y-%m"),
                    timezone=TZ, stale=stale, total=sum(s["total"] for s in sources.values()),
                    retrieved_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                    returned=len(results), skipped=skipped, skipped_count=len(skipped), missing=missing,
                    partial=bool(skipped or missing), paging_complete=True,
                    note=("Latest data over three calendar months behind in at least one table. " if stale else "") +
                         "Historical only. ACT is the territory total. Maternity figures are not expected "
                         "for University of Canberra Hospital. Keep <5 as printed, exact value unknown." +
                         (f" No rows published in {' or '.join(empty)}. Those figures are unknown." if empty else ""))
        if not results:
            raise ValueError("No verifiable records for requested month and location")
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, f"Missing {TZ} time zone", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify hospital data: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{m['report_month']} {TZ} | latest {m['latest_data']} | {m['note']}")
        print(f"{m['returned']}/{m['total']} rows | {m['licence']} | retrieved {m['retrieved_at']}")
        for source in m["sources"].values():
            print(f"{source['source_url']} | updated {source['portal_update'] or 'unknown'} | "
                  f"latest {source['latest_data'] or 'unknown'}")
        if m["partial"]:
            print(f"Partial. {m['skipped_count']} skipped across tables. Missing", m["missing"])
            for warning in m["skipped"]:
                print(warning)
        for r in data["results"]:
            print(r["location"], r["measure"], r["group"], r["unit"],
                  "| month", r["monthly_outcome"], "|", r["financial_year"], "YTD",
                  r["financial_year_to_date_outcome"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
