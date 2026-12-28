#!/usr/bin/env python3
"""Read historical Australian Drinking Water Record community measurements."""
import html, re, unicodedata
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "auswaterquality.org"
PAGE = f"https://{HOST}/interactive-dashboard"
API = f"https://{HOST}/api"
PUBLISHER = "Australian National University"
LICENCE = "Non-commercial use subject to acknowledgement, citation and disclaimer conditions."
PARAMETERS = {"hardness": "Hardness", "fluoride": "Fluoride", "ph": "pH", "turbidity": "Turbidity",
              "sodium": "Sodium", "iron": "Iron"}
STATES = "ACT NSW NT QLD SA TAS VIC WA".split()
STATS = {"minimum": "min", "average": "avg", "maximum": "max", "percentile_95": "95th",
         "operating_average": "avg_operating"}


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


def request_key(url):
    parts = urlsplit(url)
    return (parts.scheme, parts.netloc.lower(), parts.path.rstrip("/"),
            sorted(parse_qsl(parts.query, keep_blank_values=True, errors="strict")))


def fetch_json(url):
    body, _, final = nzfetch.fetch_bytes(url, timeout=10, allowed_hosts=[HOST], max_bytes=4_000_000,
                                         accept="application/json,*/*", expect_json=True)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed endpoint or query parameters")
    return json.loads(body.decode("utf-8"))


def get(url):
    response = fetch_json(url)
    if response["success"] is not True or response.get("error"):
        raise ValueError("The dashboard did not confirm success.")
    if any(key in response for key in ("next", "page", "pagination", "hasMore", "limit", "offset")):
        raise ValueError("Unexpected pagination. Cannot verify complete coverage.")
    data = response["data"]
    if ("/scatter-chart?" in url and "message" in response
            and response["message"] != "Scatter chart retrieved successfully"):
        raise ValueError("Unrecognised chart response.")
    if data == [] and response != {"success": True, "message": "Scatter chart retrieved successfully", "data": []}:
        raise ValueError("Unrecognised empty chart response.")
    if isinstance(data, list) and (type(response.get("total", len(data))) is not int
                                  or response.get("total", len(data)) != len(data)):
        raise ValueError("Truncated dashboard response.")
    return data


def parameter_info(data, name):
    found = [p for group in data.values() for p in group if isinstance(p, dict) and p.get("name") == name]
    if len(found) != 1 or found[0]["type"] not in ("health", "aesthetic"):
        raise ValueError("Parameter missing or ambiguous in dashboard catalogue.")
    item = found[0]
    unit = item["units"]
    if not isinstance(unit, str) or not unit.strip():
        raise ValueError("Missing measurement unit.")
    return item["type"] + "Parameters", unit


def measurements(values):
    if not isinstance(values, dict) or not any(k in values for k in STATS.values()):
        raise ValueError("Missing measurement fields")
    stats = {label: values.get(key) for label, key in STATS.items()}
    invalid = []
    for label, number in stats.items():
        if number is not None and (type(number) not in (int, float) or not math.isfinite(number)):
            if label == "operating_average" and any(k in values for k in ("min", "avg", "max", "95th")):
                stats[label] = None
                invalid.append("avg_operating")
                continue
            raise ValueError("Unexpected measurement format")
    count, frequency = values.get("spls"), values.get("spls_frq")
    if count is not None and (type(count) is not int or count < 0):
        invalid.append("spls")
        count = None
    if frequency is not None and (not isinstance(frequency, str) or not frequency.strip()):
        invalid.append("spls_frq")
        frequency = None
    return dict(stats, sample_count=count, sampling_frequency=frequency), invalid


def select(rows, state, year, parameter, field, unit, query, meta):
    if not isinstance(rows, list):
        raise ValueError("Expected a list of community observations.")
    results, skipped = [], []
    ids = Counter(r["_id"] for r in rows if isinstance(r, dict) and isinstance(r.get("_id"), str))
    names = Counter()
    for pos, row in enumerate(rows, 1):
        name = record_id = None
        # A conflicting selection can mean the server ignored a filter, even
        # when this particular observation has no usable measurements or ID.
        if isinstance(row, dict):
            community = row.get("community")
            region = community.get("state") if isinstance(community, dict) else None
            if (row.get("year", year) != year
                    or isinstance(region, dict) and region.get("code", state) != state):
                raise ValueError("Response contains a different state or year.")
        try:
            if not isinstance(row, dict):
                raise ValueError("Invalid chart record")
            record_id = row.get("_id")
            community = row["community"]
            name = community["name"]
            if not isinstance(name, str) or not plain(name):
                raise ValueError("Missing community name")
            names[plain(name)] += 1
            if not isinstance(record_id, str) or not record_id.strip() or ids[record_id] != 1:
                raise ValueError("Missing or duplicate chart record ID")
            if "year" not in row or not isinstance(region, dict) or "code" not in region:
                raise ValueError("Missing state or year")
            stats, invalid = measurements(row[field])
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            skipped.append(dict(row=pos, community=name if isinstance(name, str) else None,
                                record_id=record_id if isinstance(record_id, str) else None, reason=str(exc)))
            continue
        if invalid:
            skipped.append(dict(row=pos, community=name, record_id=record_id, fields=invalid,
                                reason="Invalid optional fields omitted, remaining measurements retained"))
        if query in plain(name):
            results.append(dict(community=name, record_id=record_id, state=state, year=year, parameter=parameter,
                                unit=unit, **stats))
    meta.update(partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, chart_rows=len(rows))
    if rows and not results:
        if skipped:
            raise ValueError("No verified match in incomplete chart")
        raise InputError("No matching community among reported observations for this selection.")
    for record in results:
        record["ambiguous_name"] = names[plain(record["community"])] > 1
    return results


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("state", type=str.upper, choices=STATES)
    parser.add_argument("year", type=int, help="Dashboard reporting year")
    parser.add_argument("parameter", type=str.lower, choices=PARAMETERS, metavar="parameter", help=", ".join(PARAMETERS))
    parser.add_argument("community", help="Part of the published community name")
    parser.add_argument("--json", action="store_true")
    meta = provenance(PAGE, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        query = plain(args.community)
        if not query or not 1000 <= args.year <= datetime.now(timezone.utc).year:
            raise InputError("Enter a community name and a valid historical reporting year.")
        name = PARAMETERS[args.parameter]
        catalog = API + "/parameters"
        meta["source_url"] = catalog
        field, unit = parameter_info(get(catalog), name)
        url = API + "/adwr/scatter-chart?" + urlencode(dict(
            year=args.year, state=args.state, locationType="All", parameter=name))
        meta.update(source_url=url, parameter_catalogue=catalog, dashboard=PAGE)
        rows = get(url)
        results = select(rows, args.state, args.year, name, field, unit, query, meta)
        meta.update(provenance(url, PUBLISHER, licence=LICENCE, latest_data=str(args.year) if rows else None))
        date = datetime.fromisoformat(meta["retrieved_at"].replace("Z", "+00:00")).strftime("%d %B %Y")
        meta.update(citation=f"{PUBLISHER}. ({date}). Australian Drinking Water Record [Data set]. https://auswaterquality.org",
                    matches=len(results), paging_complete=True,
                    coverage="Historical chart records only. Reporting periods and methods vary. "
                             "Missing statistics are unknown. No current safety assessment.")
        if not rows:
            meta["requested_year"] = args.year
            meta["coverage"] += f" No observations listed for {args.year}. Coverage and water quality are unknown."
        return result_envelope(results, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.Blocked as exc:
        return error_envelope(4, f"network error: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except (nzfetch.UnexpectedReply, KeyError, TypeError, ValueError, AttributeError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify dashboard data: {exc}", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(5, f"network error: {exc}", meta, retry_after=exc.retry_after)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], file=sys.stderr)
        if m.get("partial"):
            print("Skipped", m["skipped_count"], *m["skipped"], file=sys.stderr)
    else:
        print(m["citation"], m["licence"], m["coverage"], sep="\n")
        print(f"{m['matches']} matching records in {m['chart_rows']} chart rows (one complete response)")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            if r["ambiguous_name"]:
                print(f"Multiple records share this community name. Record {r['record_id']}")
            print(f"{r['community']}, {r['state']} | {r['year']} | {r['parameter']} ({r['unit']})")
            fields = (*STATS, "sample_count", "sampling_frequency")
            print("  " + ", ".join(f"{k}: {r[k] if r[k] is not None else 'unknown'}" for k in fields))
        print(m["source_url"], m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
