#!/usr/bin/env python3
"""Read the GVP Holocene eruption catalogue for New Zealand."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import re
import unicodedata
import nzfetch  # noqa: E402

HOST = "webservices.volcano.si.edu"
URL = "https://webservices.volcano.si.edu/geoserver/GVP-VOTW/wfs"
OWNER = "Smithsonian Institution Global Volcanism Program"
LICENCE = "CC0 except where otherwise indicated"
NOTICE = ("Holocene catalogue, including uncertain eruptions. Negative years are BCE. "
          "Missing end dates do not imply ongoing activity. No live alert or hazard information.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok):
    if not ok:
        raise ValueError("Unexpected GVP catalogue data")


def query(layer, expression, limit):
    params = dict(service="WFS", version="2.0.0", request="GetFeature",
                  typeNames="GVP-VOTW:Smithsonian_VOTW_Holocene_" + layer,
                  count=limit, outputFormat="application/json", cql_filter=expression)
    if layer == "Volcanoes":
        params["propertyName"] = "Volcano_Number,Volcano_Name,Country"
    return URL + "?" + urlencode(params, safe=",():")


def fetch(url):
    data = nzfetch.fetch_json(url, allowed_hosts={HOST}, max_bytes=2_000_000, timeout=15)
    require(isinstance(data, dict) and data.get("type") == "FeatureCollection")
    features = data.get("features")
    require(isinstance(features, list) and features)
    for field in ("numberReturned", "numberMatched", "totalFeatures"):
        if type(data.get(field)) is not int or data[field] != len(features):
            raise ValueError("Incomplete GVP response or unexpected feature counts")
    require(not data.get("next"))
    return [f.get("properties") if isinstance(f, dict) else None for f in features]


def index(rows, field, skipped):
    def key(row):
        return row.get(field) if isinstance(row, dict) and type(row.get(field)) is int else None

    counts = Counter(key(row) for row in rows)
    for pos, row in enumerate(rows, 1):
        number = key(row)
        if number is None or not 0 < number < 10**9 or counts[number] > 1:
            skipped.append({"field": field, "position": pos, "id": number})
        else:
            yield number, row


def volcanoes(rows, skipped):
    names = {}
    for number, row in index(rows, "Volcano_Number", skipped):
        if row.get("Country") != "New Zealand":
            if row.get("Country"):
                raise ValueError("GVP country filter not respected")
            skipped.append({"volcano": number})
            continue
        name = row.get("Volcano_Name")
        if isinstance(name, str) and name.strip():
            names[number] = name
        else:
            skipped.append({"volcano": number})
    require(names)
    return names


def optional_int(value, low, high):
    require(value is None or type(value) is int and low <= value <= high)
    return value


def date_fields(row, prefix):
    year = optional_int(row[prefix+"Year"], -20000, 9999)
    month = optional_int(row[prefix+"Month"], 0, 12) or None
    day = optional_int(row[prefix+"Day"], 0, 31) or None
    ym = row[prefix+"YearModifier"]
    dm = row[prefix+"DayModifier"]
    yu = optional_int(row[prefix+"YearUncertainty"], 0, 20000)
    du = optional_int(row[prefix+"DayUncertainty"], 0, 20000)
    require(ym in (None, "?", "<", ">") and dm in (None, "?", "<", ">"))
    if year is None:
        require(prefix == "EndDate" and not any((month, day, ym, dm, yu, du)))
        return None
    require(year != 0 and (day is None or month is not None))
    if day:
        require(day <= (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[month-1])
    return dict(year=year, month=month, day=day, year_modifier=ym, day_modifier=dm,
                uncertainty_years=yu, uncertainty_days=du)


def eruptions(rows, names, skipped):
    results = []
    for number, row in index(rows, "Eruption_Number", skipped):
        try:
            key = row["Volcano_Number"]
            require(type(key) is int and names[key] == row["Volcano_Name"])
            require(row["Activity_Type"] in ("Confirmed Eruption", "Uncertain Eruption"))
            require(all(x is None or isinstance(x, str) for x in
                        (row["StartEvidenceMethod"], row["ActivityArea"], row["ActivityUnit"])))
            require(row["ExplosivityIndexModifier"] in (None, "?", "+", "-", ">", "<"))
            results.append(dict(eruption_number=number, volcano_number=key, volcano=names[key],
                                activity_type=row["Activity_Type"], start=date_fields(row, "StartDate"),
                                end=date_fields(row, "EndDate"), evidence=row["StartEvidenceMethod"],
                                area=row["ActivityArea"], unit=row["ActivityUnit"],
                                vei_max=optional_int(row["ExplosivityIndexMax"], 0, 8),
                                vei_modifier=row["ExplosivityIndexModifier"]))
        except (ValueError, KeyError, TypeError):
            skipped.append({"eruption": number})
    require(results)
    return sorted(results, key=lambda x: tuple(x["start"][k] or 0 for k in ("year", "month", "day")),
                  reverse=True)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--volcano", help="Substring of GVP volcano name, ignoring macrons")
    parser.add_argument("--year", type=int, help="Reported start year only, negative for BCE")
    parser.add_argument("--json", action="store_true")
    url = query("Volcanoes", "Country='New Zealand'", 200)
    try:
        args = parser.parse_args(argv)
        if args.year is not None and not 0 < abs(args.year) <= 20000:
            parser.error("Use a nonzero year, negative for BCE")
        if args.volcano is not None and not plain(args.volcano):
            parser.error("Supply a volcano name")
        skipped = []
        volcano_url = url
        names = volcanoes(fetch(url), skipped)
        ids = ",".join(map(str, sorted(names)))
        url = query("Eruptions", f"Volcano_Number IN ({ids})", 1000)
        data = fetch(url)
        rows = eruptions(data, names, skipped)
        matches = [r for r in rows if plain(args.volcano or "") in plain(r["volcano"])
                   and (args.year is None or args.year == r["start"]["year"])]
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=str(rows[0]["start"]["year"]))
        meta.update(volcano_url=volcano_url, volcano_count=len(names), total_eruptions=len(data),
                    matches=len(matches), paging_complete=True, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, notice=NOTICE,
                    timezone="Catalogue dates as published, zone unspecified")
        if not matches:
            return error_envelope(2, "No matching readable eruption. Check the GVP name and start year.", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), provenance(url, OWNER))


def describe(parts):
    if not parts:
        return "unknown"
    text = str(parts["year"]) + (parts["year_modifier"] or "")
    for k in ("month", "day"):
        if parts[k]:
            text += f"-{parts[k]:02}"
    text += parts["day_modifier"] or ""
    for k in ("years", "days"):
        if parts["uncertainty_"+k] is not None:
            text += f" ±{parts['uncertainty_'+k]} {k}"
    return text


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(OWNER, "| retrieved", m["retrieved_at"], "|", m["source_url"])
        if "matches" in m:
            print("{matches} matches from {total_eruptions} eruption entries | all pages read | {timezone}".format(**m))
            print(NOTICE)
            if m["partial"]:
                print("Partial, skipped", m["skipped_count"], m["skipped"])
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        for r in data["results"]:
            vei = "unknown" if r["vei_max"] is None else str(r["vei_max"]) + (r["vei_modifier"] or "")
            print(r["volcano"], r["volcano_number"], "|", r["eruption_number"], r["activity_type"],
                  "| start", describe(r["start"]), "| end", describe(r["end"]), "| VEI", vei,
                  "| evidence", r["evidence"] or "unknown", "|", r["area"] or "", r["unit"] or "")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
