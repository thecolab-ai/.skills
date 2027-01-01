#!/usr/bin/env python3
"""Find historical New Zealand tsunami reports for personal non-commercial use."""
import html
import unicodedata
import argparse
from collections import Counter
import csv
from datetime import datetime
import io
import json
import math
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://tsunami.gns.cri.nz/app/data/gns_records.csv"
OWNER = "Earth Sciences New Zealand"
TERMS = "Personal non-commercial use only. https://www.gns.cri.nz/contact-us/copyright-and-disclaimer/"
WARNING = ("Incomplete historical archive, including doubtful and rejected reports. "
           "A report is not necessarily a tsunami. No current warning or safety information.")
VALIDITY = {"4": "Definite", "3": "Probable", "2": "Questionable/unlikely",
            "1": "Very doubtful/highly unlikely", "0": "Erroneous/definitely not"}
CERTAINTY = {"1": "good", "2": "questionable/uncertain/range", "": None}
GAUGE = "max_effective_peak-trough"
OBSERVED = "obs_max_peak-trough"
INUNDATION = {
    "inundation_extent_m": ("obs_extent_inundation", "Maximum horizontal extent of inundation"),
    "inundation_height_above_msl_m": ("obs_height_max_inundation", "Maximum inundation height above mean sea level"),
    "height_at_inundation_limit_m": ("obs_height_max_at-inundation", "Maximum height at inundation limit"),
}
FIELDS = ("id trigger_event_id placename date_from date_to date_specificity date_certainty "
          "year_comment month_comment day_comment validity is_tsunami_observed "
          "is_tsunami_observed_certainty").split() + [
              k + suffix for k in (GAUGE, OBSERVED) for suffix in ("_lower", "_upper", "_certainty")]
INUNDATION_FIELDS = [prefix + suffix for prefix, _ in INUNDATION.values()
                     for suffix in ("_lower", "_upper", "_certainty", "_comment")]


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def measurement(row, prefix):
    def number(s):
        if not s:
            return None
        value = float(s)
        if not math.isfinite(value) or value < 0:
            raise ValueError
        return value

    lo = number(row[prefix + "_lower"])
    hi = number(row[prefix + "_upper"])
    if lo is not None and hi is not None and lo > hi:
        raise ValueError
    return dict(lower=lo, upper=hi, certainty=CERTAINTY[row[prefix + "_certainty"]])


def report(row):
    specificity = row["date_specificity"]
    pattern = {"y": "%Y", "m": "%Y-%m", "d": "%Y-%m-%d"}[specificity]

    def date(s):
        if not re.fullmatch(r"[0-9]{1,2}/[0-9]{1,2}/[0-9]{4}", s):
            raise ValueError
        return datetime.strptime(s, "%d/%m/%Y").strftime(pattern)

    start = date(row["date_from"])
    end = date(row["date_to"]) if row["date_to"] else None
    if (end and end < start) or not row["placename"] or not row["trigger_event_id"].isdigit():
        raise ValueError
    # Some bounds contain a range or a qualifier such as "NOT OBSERVED".
    inundation, unavailable = {}, []
    for key, (prefix, _) in INUNDATION.items():
        try:
            bounds = {field: row[prefix + "_" + field] or None for field in ("lower", "upper", "comment")}
            bounds["certainty"] = CERTAINTY[row[prefix + "_certainty"]]
        except KeyError:
            # A missing column or unknown certainty affects this measurement alone.
            bounds = dict(lower=None, upper=None, comment=None, certainty=None)
            unavailable.append(key)
        inundation[key] = bounds
    if unavailable:
        inundation["unavailable_measurements"] = unavailable
    return dict(record_id=row["id"], source_event_id=row["trigger_event_id"], place=row["placename"],
                date_from=start, date_to=end, date_certainty=CERTAINTY[row["date_certainty"]],
                date_notes=[row[key] for key in ("year_comment", "month_comment", "day_comment") if row[key]],
                validity=VALIDITY[row["validity"]],
                tsunami_observed={"TRUE": True, "FALSE": False, "": None}[row["is_tsunami_observed"]],
                observation_certainty=CERTAINTY[row["is_tsunami_observed_certainty"]],
                gauge_peak_to_trough_m=measurement(row, GAUGE),
                observational_peak_to_trough_m=measurement(row, OBSERVED), **inundation)


def parse(text):
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff"), newline=""), strict=True)
    fields = reader.fieldnames or []
    if not set(FIELDS).issubset(fields) or len(set(fields)) != len(fields):
        raise ValueError("Missing or repeated tsunami archive columns")
    selected = FIELDS + [name for name in INUNDATION_FIELDS if name in fields]
    data = list(reader)
    ids = Counter(r.get("id") for r in data)
    rows, skipped = [], []
    for pos, raw in enumerate(data, 1):
        key = raw["id"] or ""
        try:
            if None in raw or None in raw.values() or not key.isdigit() or ids[key] != 1:
                raise ValueError
            rows.append(report({k: raw[k].strip() for k in selected}))
        except (KeyError, ValueError):
            skipped.append(dict(position=pos, record_id=key or None))
    if not rows:
        raise ValueError("No readable records in tsunami archive")
    return rows, skipped


def fetch():
    body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"tsunami.gns.cri.nz"}, max_bytes=4_000_000, timeout=15,
                                        expect_json=False)
    if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
        raise ValueError("Redirect changed the tsunami archive")
    return body.decode("utf-8")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--place", help="Case-insensitive placename substring")
    parser.add_argument("--year", help="Four-digit year in the published site date range")
    parser.add_argument("--event", help="Source event ID in the NZ tsunami database")
    parser.add_argument("--record", help="Individual site record ID")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if all(arg is None for arg in (args.place, args.year, args.event, args.record)):
            parser.error("Choose --place, --year, --event or --record")
        if args.place is not None and not plain(args.place):
            parser.error("Use a nonblank placename")
        if args.year is not None and not re.fullmatch(r"[1-9][0-9]{3}", args.year):
            parser.error("Use a four-digit year")
        if args.event is not None and not re.fullmatch(r"[1-9][0-9]*", args.event):
            parser.error("Use a positive source event ID")
        if args.record is not None and not re.fullmatch(r"[1-9][0-9]*", args.record):
            parser.error("Use a positive site record ID")
    except ValueError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    try:
        text = fetch()
        rows, skipped = parse(text)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, csv.Error) as exc:
        return error_envelope(6, str(exc), provenance(URL, OWNER))
    place = plain(args.place or "")
    matches = [r for r in rows if place in plain(r["place"])
               and (not args.record or r["record_id"] == args.record)
               and (not args.event or r["source_event_id"] == args.event)
               and (not args.year or r["date_from"][:4] <= args.year <= (r["date_to"] or r["date_from"])[:4])]
    latest = max((r["date_to"] or r["date_from"] for r in rows), default=None)
    meta = provenance(URL, OWNER, licence=TERMS, latest_data=latest)
    meta.update(total_records=len(rows)+len(skipped), matches=len(matches), paging_complete=True,
                skipped_count=len(skipped), skipped=skipped, partial=True,
                timezone="Site dates as published, zone unspecified", warning=WARNING)
    if latest[:4] < "2019" or not text.endswith("\n"):
        meta["warning"] += " File may be truncated or older than the verified archive."
    if any("unavailable_measurements" in r for r in matches):
        meta["warning"] += " Some inundation measurements are unreadable. See unavailable_measurements."
    if not matches and skipped:
        return error_envelope(6, "Skipped reports could match. Occurrence unknown.", meta)
    if not matches:
        return error_envelope(2, "No matching readable report. Occurrence unknown.", meta)
    return result_envelope(matches, meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(OWNER, URL, "| retrieved", m["retrieved_at"])
        print(TERMS, m.get("warning", WARNING))
        if "matches" in m:
            print("{matches} matches from {total_records} rows in one file | latest record date "
                  "{latest_data} | {timezone}".format(**dict(m, latest_data=m.get("latest_data", "unknown"))))
            if m["skipped"]:
                print("Skipped", m["skipped_count"], m["skipped"])
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        for row in data["results"]:
            print("Record {record_id} | event {source_event_id} | {place} | {validity}".format(**row))
            print(" Site dates", row["date_from"], "to", row["date_to"] or "unknown",
                  row["date_certainty"] or "unknown certainty", *row["date_notes"])
            print(" Tsunami observed", {None: "unknown", True: "yes", False: "no"}[row["tsunami_observed"]],
                  row["observation_certainty"] or "unknown certainty")
            for label, key in (("Tide gauge", "gauge"), ("Observational", "observational")):
                values = row[key + "_peak_to_trough_m"]
                print(" " + label, "maximum peak-to-trough (m)", *[
                    f"{k}={v if v is not None else 'unknown'}" for k, v in values.items()])
            for key, (_, label) in INUNDATION.items():
                values = row[key]
                if key in row.get("unavailable_measurements", []):
                    print(" " + label, "(m) unknown (missing column or invalid certainty)")
                elif any(values.values()):
                    print(" " + label, "(m)", *[
                        f"{k}={v or 'unknown'}" for k, v in values.items() if k != "comment" or v])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
