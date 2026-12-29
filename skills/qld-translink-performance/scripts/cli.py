#!/usr/bin/env python3
"""Read one monthly Translink patronage or service performance report."""
import argparse
import html
import unicodedata
import csv
import io
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Translink, Queensland Department of Transport and Main Roads"
HOST = "www.data.qld.gov.au"
CATALOGUE = "https://www.data.qld.gov.au/dataset/translink-monthly-performance-data"
BASE = "https://www.data.qld.gov.au/dataset/b33b4ed9-0db4-4c1b-8f85-664ca0d42a54/resource/"
URLS = {
    "seq": BASE + "c49df919-5c0d-4bd2-9e43-776509b95ef6/download/patronage-southeast-queensland.csv",
    "regional": BASE + "ab30c308-7bea-4f47-8813-d6536532db93/download/patronage-rest-of-queensland.csv",
    "train": BASE + "be4b691e-6bf7-40e0-91d3-22a6aabf8fb1/download/citytrain-punctuality.csv",
    "train-reliability": BASE + "816907c5-40c9-4de2-ae87-b7a6db84ba03/download/citytrain-reliability.csv",
    "tram": BASE + "549c7dde-ab85-45ba-8b56-ead8f2f31129/download/seq-tram-punctuality-and-reli.csv",
    "bus": BASE + "e12aa967-e3ca-491f-9b70-60bbea3f296e/download/seq-bus-punctuality.csv",
}
MODES = {
    "seq": {"Bus", "Ferry", "Tram", "Citytrain"},
    "regional": {"Regional Urban Bus", "Regional Ferry", "Traveltrain", "Regional Air", "Long Distance Bus"},
}
COLUMNS = {
    "train": ["Citytrain: On-time running (combined peaks)"],
    "train-reliability": ["Citytrain: Reliability"],
    "tram": ["SEQ Tram: Punctuality", "SEQ Tram: Reliability"],
    "bus": ["SEQ Bus: On-time running (overall)"],
}
NOTES = {
    "seq": "Passenger trips in South East Queensland.",
    "regional": ("Rest of Queensland. Includes subsidised long distance bus, Traveltrain and regional air "
                 "alongside regional urban bus and ferry."),
    "train": "Citytrain average on-time running during combined peaks.",
    "train-reliability": "Citytrain services operated without cancellation.",
    "tram": "SEQ tram arrivals at advertised times and scheduled trips serving all stations, respectively.",
    "bus": "South East Queensland bus on-time running overall.",
}
MIN_MONTHS = {"seq": 34, "regional": 34, "tram": 34, "bus": 35, "train": 15, "train-reliability": 15}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
AEST = timezone(timedelta(hours=10))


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


def parse(body, args, meta, today):
    if not body.endswith("\n"):
        raise ValueError("Missing CSV line ending")
    report = args.report
    columns = COLUMNS.get(report, ["Mode", "Passenger trips"])
    reader = csv.reader(io.StringIO(body.removeprefix("\ufeff")), strict=True)
    if next(reader, None) != ["Month-Year", *columns]:
        raise ValueError("Changed report columns")
    data = {}
    periods = set()
    for raw, *values in reader:
        name, year = raw.split("-")
        if not re.fullmatch(r"20[0-9]{2}", year) or name not in MONTHS or len(values) != len(columns):
            raise ValueError("Invalid reporting period or row width")
        month = MONTHS.index(name) + 1
        period = f"{year}-{month:02d}"
        periods.add(int(year) * 12 + month)
        rows = data.setdefault(period, {})
        if report in MODES:
            key, trips = values
            if key not in MODES[report] or not re.fullmatch("[0-9]+", trips):
                raise ValueError("Unknown mode or missing passenger count")
            record = dict(mode=key, passenger_trips=int(trips))
        else:
            key = report
            if any(not re.fullmatch(r"0(?:\.[0-9]+)?|1(?:\.0+)?", v) for v in values):
                raise ValueError("Missing or out-of-range proportion")
            record = dict(proportions=dict(zip(columns, values)))
        if key in rows:
            raise ValueError("Duplicate observation")
        rows[key] = dict(month=period, **record)
    if len(periods) < MIN_MONTHS[report] or max(periods) - min(periods) + 1 != len(periods):
        raise ValueError("Incomplete monthly coverage")
    if report in MODES and any(set(group) != MODES[report] for group in data.values()):
        raise ValueError("Missing mode in patronage report")
    age = today.year * 12 + today.month - max(periods)
    if age < 1:
        raise ValueError("Future or unfinished reporting month")
    latest = max(data)
    target = args.month or latest
    if target not in data:
        raise InputError(f"Month unavailable. File covers {min(data)} to {latest}")
    available = data[target]
    matches = [r for key, r in available.items() if not args.mode or plain(args.mode) == plain(key)]
    if not matches:
        raise InputError("Unknown mode for this report. Use " + ", ".join(sorted(available)))
    meta.update(latest_data=latest, month=target, report=report, coverage=NOTES[report],
                timezone="Queensland AEST (UTC+10)", unit="passenger trips" if report in MODES else "proportion (0–1)",
                months_in_file=len(periods), total=len(available), returned=len(matches), paging_complete=True,
                possibly_stale=age > 2, warning="Historical monthly report. Other files may cover different months.")
    return result_envelope(matches, meta)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("report", choices=URLS)
    parser.add_argument("--month", help="YYYY-MM, default latest in the selected file")
    parser.add_argument("--mode", type=str.strip, help="exact mode for seq or regional only")
    parser.add_argument("--json", action="store_true")
    url = CATALOGUE
    try:
        args = parser.parse_args(argv)
        url = URLS[args.report]
        if args.month is not None and not re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Expected YYYY-MM")
        if args.mode is not None and (not plain(args.mode) or args.report not in MODES):
            raise InputError("--mode needs a passenger mode and the seq or regional report")
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=500_000)
        # The portal answers from its file store, under the same resource ID and file name.
        resource, name = url.removeprefix(BASE).split("/download/")
        store = re.escape(f"https://{HOST}") + r"/[a-z0-9-]+/resources/" + re.escape(resource + "/" + name)
        if final != url and not re.fullmatch(store, final.partition("?")[0]):
            raise ValueError("Download redirected to another file")
        return parse(body.decode("utf-8"), args, provenance(url, OWNER, licence="CC BY 3.0 Australia"), datetime.now(AEST))
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, csv.Error) as exc:
        code, message = 6, f"Cannot verify Translink report: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | retrieved {meta['retrieved_at']} | {meta['source_url']}")
        print(f"{meta['month']} AEST | {meta['returned']} of {meta['total']} rows | {meta['unit']}")
        print(meta["coverage"], meta["warning"])
        if meta["possibly_stale"]:
            print("Possibly stale. Last published month", meta["latest_data"])
        for row in data["results"]:
            if "mode" in row:
                print(row["mode"], row["passenger_trips"])
            else:
                for measure, value in row["proportions"].items():
                    print(measure, value)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
