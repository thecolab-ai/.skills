#!/usr/bin/env python3
"""Read monthly ACT walk-in centre presentations, waits and outcomes."""
import html
import unicodedata
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import time
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.data.act.gov.au"
ACTIVITY = "5yvp-n5nr"
PERFORMANCE = "d5kk-wen7"
LOCATIONS = ("ACT", "Belconnen", "Dickson", "Gungahlin", "Tuggeranong", "Weston Creek")
VISITS = "Walk-in centre presentations"
WAIT = "Median wait time to treatment in walk-in centre"
OUTCOME = "Walk-in centre presentation outcomes"
GROUPS = ("Did not wait", "GP referral", "Left at own risk", "Referred home", "Referred to ED")
EXPECTED = {ACTIVITY: {(VISITS, "All")},
            PERFORMANCE: {(WAIT, "All")} | {(OUTCOME, g) for g in GROUPS}}
TZ = "Australia/Sydney"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def centre_name(value):
    name = re.sub(r" (?:wic|walk in centre)$", "", plain(value))
    # The ACT activity dashboard labels the Dickson centre Inner North.
    return "dickson" if name in ("inner north", "inner north (dickson)") else name


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=15, max_bytes=2000000,
        accept="application/json,*/*", expect_json=True)
    requested, received = urlsplit(url), urlsplit(final)
    if (received._replace(query="", fragment="") != requested._replace(query="")
            or parse_qs(received.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("ACT dataset or query changed on redirect")
    return json.loads(raw.decode("utf-8"))


def read_table(dataset, now):
    base = f"https://{HOST}/resource/{dataset}.json"
    total, = fetch(base + "?$select=count(*),max(:updated_at)")
    time.sleep(1)
    url = base + "?$select=*,:updated_at&$limit=5001"
    rows = fetch(url)
    if not isinstance(rows, list) or len(rows) > 5000 or total["count"] != str(len(rows)):
        raise ValueError(f"{dataset} truncated or oversized")
    if not rows:
        if total != {"count": "0"}:
            raise ValueError(f"{dataset} unexpected empty count reply")
        return [], None, dict(source_url=url, total=0, portal_update=None, latest_data=None, stale=False)
    if set(total) != {"count", "max_updated_at"}:
        raise ValueError(f"{dataset} unexpected count reply")
    stamp = total["max_updated_at"]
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


def record(row, period, dataset, updated):
    start = period.year if period.month >= 7 else period.year - 1
    if row["financial_year"] != f"{start}-{(start+1)%100:02d}":
        raise ValueError("financial year mismatch")
    if datetime.fromisoformat(row[":updated_at"].replace("Z", "+00:00")) > updated:
        raise ValueError("inconsistent row timestamp")
    location = row["location"]
    if dataset == ACTIVITY:
        measure, group = row["measure"], "All"
    else:
        measure, group = row["measure_name"], row["group_description"]
    if location not in LOCATIONS or (measure, group) not in EXPECTED[dataset]:
        raise ValueError("unexpected centre, measure or group")
    percentage = measure == OUTCOME
    if row["unit_of_measure"] != ("Percentage" if percentage else "Number"):
        raise ValueError("unexpected unit")
    result = dict(location=location, measure=measure, group=group, dataset=dataset,
                  financial_year=row["financial_year"], unit_of_measure=row["unit_of_measure"])
    for field in ("monthly_outcome", "financial_year_to_date_outcome"):
        value = row[field]
        if percentage and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value) and float(value) <= 100:
            result[field] = float(value)
        elif not percentage and re.fullmatch(r"[0-9]+", value):
            result[field] = int(value)
        else:
            raise ValueError(f"invalid {field}")
    return (location, measure, group), result


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, default latest published month")
    parser.add_argument("--location", type=centre_name, help="centre name (including Inner North) or ACT for territory total")
    parser.add_argument("--json", action="store_true")
    meta = provenance(f"https://{HOST}/d/{ACTIVITY}", "ACT Government",
                      licence="Australian Capital Territory. No dataset-specific licence stated.")
    try:
        args = parser.parse_args(argv)
        selected = [place for place in LOCATIONS if args.location is None or plain(place) == args.location]
        if not selected:
            raise Invalid("Choose " + ", ".join(LOCATIONS))
        if args.month is not None and not re.fullmatch(r"[1-9][0-9]{3}-(0[1-9]|1[0-2])", args.month):
            raise Invalid("Use YYYY-MM")
        now = datetime.now(ZoneInfo(TZ))
        reports, sources, skipped = {}, {}, []
        failed = {}
        for dataset in EXPECTED:
            if sources:
                time.sleep(1)
            try:
                rows, updated, source = read_table(dataset, now)
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError, nzfetch.FetchError) as exc:
                if isinstance(exc, nzfetch.FetchError) and (isinstance(exc, nzfetch.Blocked) or exc.limited) and not sources:
                    raise  # Both tables use the same host.
                failed[dataset] = exc
                sources[dataset] = dict(source_url=f"https://{HOST}/resource/{dataset}.json", total=None,
                                        portal_update=None, latest_data=None, stale=False, error=str(exc))
                continue
            sources[dataset] = source
            if not rows:
                continue
            first = {}
            for index, row in enumerate(rows, 1):
                try:
                    period = period_of(row, updated)
                    key, item = record(row, period, dataset, updated)
                    report = reports.setdefault(period, {})
                    if key in report:
                        if report[key] is not None:
                            skipped.append(dict(dataset=dataset, row=first[period, key], location=key[0],
                                                period=row["time_period"], group=row.get("group_description"),
                                                reason="duplicate, all values withheld"))
                        report[key] = None
                        raise ValueError("duplicate, all values withheld")
                    first[period, key] = index
                    report[key] = item
                except (KeyError, AttributeError, ValueError, TypeError, OverflowError) as exc:
                    info = row if isinstance(row, dict) else {}
                    skipped.append(dict(dataset=dataset, row=index, location=info.get("location"),
                                        period=info.get("time_period"), group=info.get("group_description"),
                                        reason=str(exc)))
            if not first:
                failed[dataset] = ValueError(f"{dataset} has no readable periods")
                source.update(latest_data=None, stale=False, error=str(failed[dataset]))
                continue
            # A duplicate may have invalidated the last usable value in a month.
            periods = {period for period, key in first if reports[period][key] is not None}
            if not periods:
                source.update(latest_data=None, stale=False)
                continue
            latest = max(periods)
            source.update(latest_data=latest.strftime("%Y-%m"),
                          stale=(now.year-latest.year)*12 + now.month-latest.month > 3)
        reports = {period: report for period, report in reports.items() if any(report.values())}
        if failed and not reports:
            raise next(iter(failed.values()))
        if not reports and skipped:
            meta.update(sources=sources, skipped=skipped, skipped_count=len(skipped), partial=True)
            raise ValueError("No verifiable walk-in records")
        if not reports:
            meta.update(sources=sources, latest_data=None, report_month=args.month, timezone=TZ, stale=False,
                        total=0, returned=0, skipped=[], skipped_count=0, missing=[], partial=False, paging_complete=True,
                        note="No activity or performance listed. Clinic activity unknown.")
            return result_envelope([], meta)
        latest = max(reports)
        period = datetime.strptime(args.month, "%Y-%m").date() if args.month else latest
        if period not in reports:
            if failed:
                raise next(iter(failed.values()))
            if skipped:
                meta.update(sources=sources, skipped=skipped, skipped_count=len(skipped), partial=True)
                raise ValueError(f"Cannot verify {args.month} with unreadable rows")
            raise Invalid(f"No published data for {args.month}. Latest {latest:%Y-%m}")
        results, missing = [], []
        for location in selected:
            for measures in EXPECTED.values():
                for measure, group in sorted(measures):
                    item = reports[period].get((location, measure, group))
                    if item:
                        results.append(item)
                    else:
                        missing.append(dict(location=location, measure=measure, group=group))
        stale = any(s["stale"] for s in sources.values())
        meta.update(sources=sources, latest_data=latest.strftime("%Y-%m"), report_month=period.strftime("%Y-%m"),
                    timezone=TZ, stale=stale, total=sum(s["total"] or 0 for s in sources.values()),
                    retrieved_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                    returned=len(results), skipped=skipped, skipped_count=len(skipped), missing=missing,
                    partial=bool(skipped or missing or failed), paging_complete=not failed,
                    note=("Latest data over three calendar months behind in at least one table. " if stale else "") +
                         "Historical only. ACT is the total. Median wait duration unit unknown.")
        for dataset, label in ((ACTIVITY, "activity"), (PERFORMANCE, "performance")):
            if dataset in failed:
                meta["note"] += f" {label.capitalize()} unavailable. Totals and latest month cover readable tables only."
            elif not sources[dataset]["total"]:
                meta["note"] += f" No {label} listed. Coverage unknown."
        if not results:
            raise ValueError("No verifiable records for requested month and location")
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, f"Missing {TZ} time zone", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify walk-in data: {exc}", meta)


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
            print(f"{source['source_url']} | updated {source['portal_update']} | latest {source['latest_data']}")
        if m["partial"]:
            print(f"Partial. {m['skipped_count']} skipped across tables. Missing", m["missing"])
            for warning in m["skipped"]:
                print(warning)
        for r in data["results"]:
            print(r["location"], r["measure"], r["group"], r["unit_of_measure"],
                  "| month", r["monthly_outcome"], "|", r["financial_year"], "YTD",
                  r["financial_year_to_date_outcome"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
