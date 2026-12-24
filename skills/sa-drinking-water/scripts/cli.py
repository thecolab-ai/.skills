#!/usr/bin/env python3
"""Read SA Water's 12-month profiles by exact suburb or postcode."""
import argparse
import html
import unicodedata
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.sawater.com.au"
BASE = "https://" + HOST
PAGE = BASE + "/water-and-the-environment/safe-and-clean-drinking-water/your-drinking-water-profile"
FILES = BASE + "/water-quality/datasource/"
OWNER = "SA Water"
PROFILE = ("Hardness - International", "pH", "Fluoride", "Calcium", "Magnesium",
           "Sodium", "Total dissolved solids", "Alkalinity")
EMPTY_INDEX, EMPTY_PROFILES = [{"Towns_and_Suburbs": ""}], [{"Region_Name": ""}]
NOTE = "Possible supply systems only. Boundaries may split a suburb. Averages cannot establish current tap safety."
OPTIONS = dict(allowed_hosts=[HOST], timeout=15, max_bytes=4_000_000)


class Invalid(Exception):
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


def sources(page):
    if "past 12 months" not in page:
        raise ValueError("Could not verify the reporting period")
    urls = []
    for name in ("suburb", "performance"):
        path = FILES + name + "-csv-to-json.json"
        matches = re.findall(r'"(' + re.escape(path) + r'(?:\?v=[0-9.]+)?)"', page)
        if len(set(matches)) != 1:
            raise ValueError("Missing or ambiguous source link for " + name)
        urls.append(matches[0])
    return urls


def rows(data, first, columns):
    # Both CSV conversions end in one empty record containing only the first key.
    if not isinstance(data, list) or not data or data[-1] != {first: ""}:
        raise ValueError("Empty or incomplete " + first + " export")
    for record in data[:-1]:
        if not isinstance(record, dict) or not all(
            isinstance(record[key], str) and record[key].strip() for key in columns
        ):
            raise ValueError("Missing profile field")
        yield record


def systems(data, query):
    if data == EMPTY_INDEX:
        return {}
    matches = {}
    for row in rows(data, "Towns_and_Suburbs", ["Towns_and_Suburbs", "Postcode", "System"]):
        suburb, postcode = row["Towns_and_Suburbs"].strip(), row["Postcode"].strip()
        if not re.fullmatch("[0-9]{4}", postcode):
            raise ValueError("Unexpected postcode format")
        if query == postcode or plain(query) == plain(suburb):
            matches.setdefault(row["System"].strip(), set()).add(suburb + " " + postcode)
    if not matches:
        raise Invalid("No SA Water profile for that exact suburb or postcode")
    return matches


def profiles(data, matches, today):
    if not matches or data == EMPTY_PROFILES:
        if matches or data != EMPTY_PROFILES:
            raise ValueError("Suburb and profile exports disagree")
        return [], None
    values = {name: {} for name in matches}
    notes = {name: set() for name in matches}
    dates = set()
    for row in rows(data, "Region_Name", ["_SystemName", "_Parameter", "Average_Value", "Units", "End_Date"]):
        system, param = row["_SystemName"].strip(), row["_Parameter"].strip()
        dates.add(row["End_Date"])
        if system not in matches or param not in PROFILE:
            continue
        if param in values[system]:
            raise ValueError("Duplicate " + param + " for " + system)
        value = row["Average_Value"].strip()
        if value != "NA" and not re.fullmatch(r"<?\s*(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?", value):
            raise ValueError("Unrecognised value for " + param)
        values[system][param] = dict(average=None if value == "NA" else value, unit=row["Units"])
        if row["Comment"].strip():
            notes[system].add(row["Comment"].strip())
    if len(dates) != 1:
        raise ValueError("Inconsistent reporting dates")
    end = datetime.strptime(dates.pop(), "%d/%m/%Y").date()
    if end > today:
        raise ValueError("Future reporting period")
    results = []
    for system, places in sorted(matches.items()):
        observed = values[system]
        if not observed:
            raise ValueError("Missing supply system " + system)
        results.append(dict(system=system, locations=sorted(places), notes=sorted(notes[system]),
                            measurements={param: observed.get(param) for param in PROFILE}))
    return results, end.isoformat()


def run(argv):
    parser = Parser(description=__doc__)
    parser.add_argument("place", help="Exact suburb or four-digit postcode")
    parser.add_argument("--json", action="store_true")
    url = PAGE
    try:
        place = parser.parse_args(argv).place.strip()
        if not place or not (any(ch.isalpha() for ch in place) or re.fullmatch("[0-9]{4}", place)):
            raise Invalid("Enter a suburb name or four-digit postcode")
        url, performance = sources(nzfetch.fetch_text(PAGE, **OPTIONS, same_page=True))
        matches = systems(nzfetch.fetch_json(url, **OPTIONS, same_page=True), place)
        index, url = url, performance
        data = nzfetch.fetch_json(url, **OPTIONS, same_page=True)
        today = datetime.now(ZoneInfo("Australia/Adelaide")).date()
        results, end = profiles(data, matches, today)
        missing = any(not v or v["average"] is None for r in results for v in r["measurements"].values())
        meta = provenance(url, OWNER, latest_data=end)
        meta.update(source_page=PAGE, index_url=index, total_systems=len(results), paging_complete=True,
                    partial=missing, scope=NOTE,
                    period=f"12 months ending {end} (Adelaide dates)" if end else "Reporting period unknown")
        if not results:
            meta["scope"] += " No suburbs or profiles are published. Supply system and water quality unknown."
        elif (today - datetime.fromisoformat(end).date()).days > 180:
            meta["scope"] += " The reporting period ended over 180 days ago."
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Adelaide time zone data required", provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Water profile unavailable: {exc}", provenance(url, OWNER))


def main(argv):
    answer = run(argv)
    meta = answer["meta"]
    if "--json" in argv:
        print(json.dumps(answer, ensure_ascii=False))
    elif "error" in answer:
        print(answer["error"]["message"], meta["source_url"], file=sys.stderr)
    else:
        print(OWNER, meta["source_page"], "retrieved", meta["retrieved_at"])
        print(meta["total_systems"], "system(s),", meta["period"], meta["scope"])
        for record in answer["results"]:
            print(record["system"], "—", ", ".join(record["locations"]))
            for param, value in record["measurements"].items():
                reading = value["average"] + " " + value["unit"] if value and value["average"] else "unknown"
                print(" ", param, reading)
            for note in record["notes"]:
                print(" ", note)
    return answer.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
