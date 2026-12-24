#!/usr/bin/env python3
"""Read recent Brisbane City Council recreational enterococci monitoring rounds."""
import argparse
import json
import re
from urllib.parse import urlencode
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch  # noqa: E402

HOST = "data.brisbane.qld.gov.au"
OWNER = "Brisbane City Council"
URL = f"https://{HOST}/api/explore/v2.1/catalog/datasets/waterway-health-recreational-enterococci-monitoring-results"
UNIT = "CFU per 100 mL"
SITES = 11
NOTICE = ("Historical samples only. NT means not tested. No current water quality, safety assessment or forecast. "
          "Individual results do not establish compliance with recreational water guidelines.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--rounds", type=int, default=2, help="number of latest reporting dates (1–6)")
    p.add_argument("--site", help="exact site name, ignoring case")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if not 1 <= args.rounds <= 6 or args.site is not None and not plain(args.site):
        p.error("expected 1–6 rounds and a nonempty site name")
    return args


def field(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("invalid monitoring record")
    return value.strip()


def record(raw):
    number = raw["site_no"]
    if type(number) is not int or not 1 <= number <= SITES:
        raise ValueError("changed site identifiers")
    stamp = field(raw["date"])
    if date.fromisoformat(stamp).isoformat() != stamp:
        raise ValueError("invalid sample date")
    label = field(raw["value"])
    if label == "NT":
        reading = None
    elif re.fullmatch("[0-9]+", label):
        reading = int(label)
    else:
        raise ValueError("unrecognised laboratory value or qualifier")
    return dict(site_no=number, site=field(raw["site_name"]), location=field(raw["location_description"]),
                date=stamp, source_value=label, tested=reading is not None, enterococci_cfu_per_100_ml=reading)


def parse(data, args, today):
    size = SITES * args.rounds
    rows, total = data["results"], data["total_count"]
    if type(total) is not int or total < size or not isinstance(rows, list) or len(rows) != min(total, size + 1):
        raise ValueError("incomplete monitoring page")
    records = [record(row) for row in rows[:size]]
    first = records[:SITES]
    expected = [(i, r["site"]) for i, r in enumerate(first, 1)]
    if len({" ".join(r["site"].casefold().split()) for r in first}) != SITES:
        raise ValueError("duplicate sites")
    dates = []
    for offset in range(0, size, SITES):
        group = records[offset:offset + SITES]
        if ([(r["site_no"], r["site"]) for r in group] != expected
                or len({r["date"] for r in group}) != 1):
            raise ValueError("inconsistent sites or incomplete sampling round")
        dates.append(group[0]["date"])
    if dates != sorted(set(dates), reverse=True) or len(rows) > size and rows[size]["date"] >= dates[-1]:
        raise ValueError("unexpected duplicate or out of order date")
    if date.fromisoformat(dates[0]) > today:
        raise ValueError("latest reporting round over 60 days old or in the future")
    if args.site:
        records = [r for r in records if plain(r["site"]) == plain(args.site)]
        if not records:
            raise InvalidInput("unknown site in recent rounds. Choose " + ", ".join(r["site"] for r in first))
    return records, dates


def display(rows, meta):
    print(f"{OWNER} | {meta['source_url']}\nRetrieved {meta['retrieved_at']} | {meta['warning']}")
    print(f"Brisbane AEST | all {len(rows)} matches in {len(meta['round_dates'])} latest rounds "
          f"| {meta['archive_rows']} archive rows")
    for row in rows:
        result = row["source_value"] + " " + UNIT if row["tested"] else "NT (not tested)"
        print(f"{row['date']} | {row['site']} | {result} | {row['location']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    url = URL
    try:
        args = arguments(argv)
        params = dict(select="site_no,site_name,date,value,location_description",
                      order_by="date desc,site_no", limit=SITES * args.rounds + 1)
        url += "/records?" + urlencode(params)
        data = nzfetch.fetch_json(url, allowed_hosts=[HOST], timeout=16, max_bytes=200_000)
        today = datetime.now(timezone(timedelta(hours=10))).date()
        rows, dates = parse(data, args, today)
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid monitoring data: "}
        message = prefix.get(code, "") + str(exc)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    meta = provenance(url, OWNER, licence="CC BY 4.0", latest_data=dates[0])
    meta.update(archive_rows=data["total_count"], round_dates=dates, sites_per_round=SITES,
                total_count=len(rows), returned=len(rows), paging_finished=True, scope="requested recent rounds",
                unit=UNIT, timezone="Australia/Brisbane", warning=NOTICE)
    if (today - date.fromisoformat(dates[0])).days > 60:
        meta["warning"] += " Stale samples. Latest round over 60 days old."
    if args.json:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
