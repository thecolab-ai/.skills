#!/usr/bin/env python3
"""Read the latest City of Gold Coast swimming water predictions and samples."""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://admin.cogc.envirosys.net.au/esys/rest/dataview/findDataByDataViewName?name=WEB_Wet_Weather_Alerts_24hours"
AEST = timezone(timedelta(hours=10))
HEADERS = [("Site Label", "text"), ("Current Day", "mm"), ("Enterococci", "CFU/100mL"),
           ("Enterococci Status", "text"), ("Test Sample Date", "DD/MM/YYYY HH:MI:SS"),
           ("Predicted Water Quality", "text"), ("Sampling Conditions Status", "text")]
PREDICTIONS = {"Pollution unlikely", "Pollution possible", "Pollution likely",
               "Algal bloom possible", "Harmful algal bloom detected", "Forecast unavailable"}
NOTICE = ("Predictions and lab samples have different dates. No closure checks or safety assessments. "
          "Times assumed Queensland AEST (UTC+10). Stale predictions withheld after 6 hours.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def reading(record, issued, now):
    values = record["results"]
    if len(values) != len(HEADERS) or record["status"] != "Valid":
        raise ValueError("Invalid site record")
    if any(values[i]["valid"] is not True for i in (0, 2, 3, 4, 5, 6)):
        raise ValueError("Invalid prediction or sample")
    site, _, count, grade, date, prediction, conditions = (v["displayValue"].strip() for v in values)
    prediction = prediction.partition(" - ")[0]
    if not site or prediction not in PREDICTIONS or grade not in {"Good", "Fair", "Poor"}:
        raise ValueError("Unknown site, prediction or sample category")
    sampled = datetime.strptime(date, "%d/%m/%Y %H:%M:%S").replace(tzinfo=AEST)
    if sampled > issued or not conditions:
        raise ValueError(f"Invalid sample time or conditions for {site}")
    if not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]+)?", count) or values[2]["operator"] != "=":
        raise ValueError(f"Unrecognised sample count for {site}")
    stale = now - issued > timedelta(hours=6)
    return dict(site=site, as_at=issued.isoformat(), prediction=None if stale else prediction,
                prediction_stale=stale, sampled_at=sampled.isoformat(), sample_grade=grade,
                enterococci_cfu_per_100ml=float(count), sampling_conditions=conditions,
                sample_older_than_18_days=now - sampled > timedelta(days=18))


def parse_report(data, now):
    rows = data["data"]
    if data["status"] != 0 or data["warnings"] or data["errors"]:
        raise ValueError("Council feed reported errors or warnings")
    if not isinstance(rows, list) or not rows or data["startRow"] != 0 or not (
            len(rows) == data["endRow"] == data["totalRows"]):
        raise ValueError("Empty or incomplete council report")
    if [(h["name"], h["units"]) for h in data["header"]] != HEADERS:
        raise ValueError("Changed column names or units")
    latest, seen = {}, set()
    for r in rows:
        code = r["pointName"]
        issued = datetime.strptime(r["sampleDate"], "%d-%b-%Y %H:%M:%S").replace(tzinfo=AEST)
        if not isinstance(code, str) or not code.strip() or issued > now or (code, issued) in seen:
            raise ValueError("Missing station, future prediction or duplicate report")
        seen.add((code, issued))
        if code not in latest or issued > latest[code][0]:
            latest[code] = (issued, r)
    result = [reading(r, issued, now) for issued, r in latest.values()]
    if len({r["site"].casefold() for r in result}) != len(result):
        raise ValueError("Duplicate location name")
    return sorted(result, key=lambda x: x["site"])


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--site", help="exact swimming location ignoring case")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    meta = provenance(URL, "City of Gold Coast", licence="Copyright Council of the City of Gold Coast")
    try:
        args = parser.parse_args(argv)
        data = nzfetch.fetch_json(URL, allowed_hosts={"admin.cogc.envirosys.net.au"},
                                  headers={"Content-Type": "application/json;charset=UTF-8"},
                                  timeout=20, max_bytes=2000000)
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        rows = parse_report(data, now)
        total = len(rows)
        if args.site is not None:
            rows = [r for r in rows if r["site"].casefold() == args.site.strip().casefold()]
            if not rows:
                raise InvalidInput("Unknown or absent site. Omit --site to list locations.")
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Invalid Gold Coast report: {exc}", meta)
    meta.update(latest_data=max(r["as_at"] for r in rows), source_records=data["totalRows"],
                reporting_sites=total, returned=len(rows), paging_complete=True, notice=NOTICE)
    return result_envelope(rows, meta)


def main(argv):
    result = lookup(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        print(f"City of Gold Coast • {URL} • retrieved {meta['retrieved_at']}\n{NOTICE}")
        print(f"{meta['returned']} of {meta['reporting_sites']} sites • {meta['source_records']} records")
        print("Site | As at | Prediction | Sampled | Sample grade | Enterococci CFU/100 mL | Conditions")
        for r in result["results"]:
            print(r["site"], r["as_at"], r["prediction"] or "stale (unknown)",
                  r["sampled_at"] + (" (>18 days old)" if r["sample_older_than_18_days"] else ""),
                  r["sample_grade"], r["enterococci_cfu_per_100ml"], r["sampling_conditions"], sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
