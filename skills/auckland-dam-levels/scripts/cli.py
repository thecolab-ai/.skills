#!/usr/bin/env python3
"""Read Watercare's Auckland drinking-water storage percentages."""
import argparse
import json
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

URL = "https://www.watercare.co.nz/home/about-us/what-we-do/water-collection-treatment-and-monitoring/water-levels-of-the-dams"
TERMS = "https://www.watercare.co.nz/home/about-us/our-organisation/terms-of-use"
DAMS = {"Waitakere", "Upper Nihotupu", "Upper Huia", "Lower Nihotupu", "Lower Huia",
        "Cosseys", "Wairoa", "Upper Mangatawhiri", "Mangatangi", "Hays Creek"}
NOTICE = ("Watercare reports uncontrolled instrument readings. Accuracy is not guaranteed. "
          "The reference period for the published average is unclear.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def chart(page):
    # The server-rendered page splits one JSON stream between script tags.
    chunks = re.findall(r'<script>self\.__next_f\.push\(\[1,(".*?")\]\)</script>', page, re.S)
    stream = "".join(json.loads(chunk) for chunk in chunks)
    marker = '"type":"TotalStorage","initialData":'
    if stream.count(marker) != 1 or "</html>" not in page:
        raise ValueError("Missing or incomplete Watercare storage chart")
    data, _ = json.JSONDecoder().raw_decode(stream, stream.index(marker) + len(marker))
    return data


def percent(value):
    if type(value) not in (int, float) or not 0 <= value <= 100:
        raise ValueError("Invalid storage percentage")
    return value


def parse(page, now):
    data = chart(page)
    stamp = data["damLevelsUpdateDate"]
    when = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=NZ)
    age = now - when.astimezone(timezone.utc)
    if age < -timedelta(minutes=10) or age > timedelta(hours=36):
        raise ValueError(f"Stale or future Watercare reading ({stamp} Auckland time)")
    rows = [{"dam": row["name"], "full_percent": percent(row["volumePercentage"])}
            for row in data["currentDamLevels"]]
    if len(rows) != len(DAMS) or {r["dam"] for r in rows} != DAMS:
        raise ValueError("Expected one reading for each of Watercare's ten dams")
    current = data["actualTotalStoragePercentage"]
    total = percent(current["volume"])
    tooltip = data["totalStorage"]["totalStorageTooltip"]
    if current["section"] != "Current storage" or total != percent(tooltip["volumePercentage"]):
        raise ValueError("Inconsistent combined storage labels or readings")
    note = NOTICE
    if age > timedelta(hours=3):
        note = "Reading more than three hours old. Check the source for updates. " + note
    summary = dict(latest_data=stamp, timezone="Pacific/Auckland (assumed, no offset published)",
                   combined_full_percent=total, last_week_full_percent=percent(tooltip["lastWeekVolumePercentage"]),
                   average_full_percent=percent(data["averageDamLevels"]), warning=note)
    return rows, summary


def normalise(value):
    return "".join(c for c in unicodedata.normalize("NFD", value.strip().casefold())
                   if not unicodedata.combining(c))


def lookup(argv):
    parser = Parser(description=__doc__)
    parser.add_argument("--dam", help="exact dam name, ignoring case and accents")
    parser.add_argument("--json", action="store_true", help="machine-readable output")

    def meta():
        return provenance(URL, "Watercare Services Limited", licence="Copyright Watercare. " + TERMS)

    try:
        args = parser.parse_args(argv)
        dam = normalise(args.dam) if args.dam is not None else None
        if dam is not None and dam not in {normalise(n) for n in DAMS}:
            raise InputError("Choose a dam from " + ", ".join(sorted(DAMS)))
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.watercare.co.nz"}, timeout=12, max_bytes=2_000_000)
        rows, summary = parse(page, datetime.now(timezone.utc))
        selected = [r for r in rows if dam is None or normalise(r["dam"]) == dam]
        return result_envelope(selected, dict(meta(), **summary, dams_in_system=len(rows),
                                              total=len(selected), paging_complete=True))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return error_envelope(6, f"Invalid Watercare snapshot: {exc}", meta())


def main(argv):
    payload = lookup(argv)
    error = payload.get("error")
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        info = payload["meta"]
        print("Watercare | {latest_data} {timezone} | retrieved {retrieved_at}\n{source_url}".format(**info))
        print("Auckland combined {combined_full_percent}% full | last week {last_week_full_percent}% "
              "| historical average {average_full_percent}%".format(**info))
        print("{total} of {dams_in_system} dams".format(**info))
        for row in payload["results"]:
            print("{dam}  {full_percent}% full".format(**row))
        print(info["warning"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
