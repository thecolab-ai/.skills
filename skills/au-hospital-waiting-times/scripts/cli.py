#!/usr/bin/env python3
"""Read historical Australian hospital waiting indicators from AIHW."""
import unicodedata
import html
import argparse
import json
import re
import sys
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "myhospitalsapi.aihw.gov.au"
BASE = "https://" + HOST + "/api/v1/"
DIRECTORY = BASE + "reporting-units?reporting_unit_type_code=H"
OWNER = "Australian Institute of Health and Welfare (AIHW), MyHospitals"
LICENCE = "© AIHW. See MyHospitals API licence notice and AIHW copyright terms."
MEASURES = {
    "surgery": ("MYH-ES", "MYH0009", "Median waiting time for elective surgery"),
    "emergency": ("MYH-ED-WAITS", "MYH0010",
                  "Percentage of patients who commenced treatment within the recommended time"),
}


def unique_fields(pairs):
    # A second field can silently replace a populated result with an empty one.
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def request_key(url):
    parts = urlsplit(url)
    query = sorted(parse_qsl(parts.query, keep_blank_values=True, errors="strict"))
    return parts.scheme, parts.netloc, parts.path.removesuffix("/"), query


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def text(value):
    require(isinstance(value, str) and value.strip(), "Missing AIHW label")
    return value


def matches(words, label):
    name = plain(label)
    if words in name:
        return True
    # Match omitted words and brackets in e.g. St Vincent's Hospital [Darlinghurst].
    tokens = set(re.findall(r"\w+", words))
    return bool(tokens) and tokens.issubset(re.findall(r"\w+", name))


def skip(skipped, item, pos, *fields):
    names = [item.get(k) for k in fields] if isinstance(item, dict) else []
    name = next((v for v in names if isinstance(v, str) and v.strip()), f"Row {pos}")
    skipped.append(dict(position=pos, name=name))


def code_counts(records, field):
    # A second row can contradict the first. Neither is safe to publish.
    return Counter(r[field] for r in records if isinstance(r, dict) and isinstance(r.get(field), str))


def directory(units, term, skipped):
    rows = []
    require(isinstance(units, list), "Missing hospital directory")
    counts = code_counts(units, "reporting_unit_code")
    for pos, item in enumerate(units, 1):
        try:
            code = text(item["reporting_unit_code"])
            name = text(item["reporting_unit_name"])
            require(item["reporting_unit_type"]["reporting_unit_type_code"] == "H"
                    and re.fullmatch("H[0-9]{4}", code) and counts[code] == 1
                    and isinstance(item["closed"], bool) and isinstance(item["private"], bool),
                    "Unexpected or duplicate hospital")
            mappings = [m["mapped_reporting_unit"] for m in item["mapped_reporting_units"]]
            states = [m["reporting_unit_code"] for m in mappings
                      if m["reporting_unit_type"]["reporting_unit_type_code"] == "S"]
            require(len(states) == 1, "Missing or ambiguous state")
            state = text(states[0])
        except (ValueError, KeyError, TypeError):
            skip(skipped, item, pos, "reporting_unit_name", "reporting_unit_code")
            continue
        if matches(term, name) or term == code.casefold():
            rows.append(dict(code=code, hospital=name, state=state,
                             closed=item["closed"], private=item["private"]))
    if units and not rows:
        require(not skipped, "Cannot verify a match in the partial hospital directory")
        raise Invalid("No matching hospital in the AIHW directory. Try a shorter name.")
    return rows


def valid_measure(action, text_value):
    if action == "surgery":
        return bool(re.fullmatch(r"[0-9]+ days?", text_value))
    return bool(re.fullmatch(r"[0-9]{1,3}%", text_value)) and int(text_value[:-1]) <= 100


def indicator_row(r, args, title, start, end):
    group = text(r["reported_measure_name"])
    value = text(r["formatted_value"])
    suppression = r["suppression"]
    if suppression:
        marker = text(suppression)
        if value == marker:
            reported = None
        else:
            base = value[:-len(marker)].strip() if value.endswith(marker) else ""
            require(bool(base) and valid_measure(args.action, base), "Unexpected suppression label")
            reported = value
    else:
        require(valid_measure(args.action, value),
                "Unexpected waiting time unit" if args.action == "surgery" else "Unexpected percentage")
        reported = value
    peer_group = r.get("peer_group_name")
    peer = r.get("formatted_peer_value")
    if not isinstance(peer_group, str) or not peer_group.strip():
        peer_group = None
    if not peer_group or not isinstance(peer, str) or not valid_measure(args.action, peer):
        peer = None
    return dict(hospital=text(r["reporting_unit_name"]), code=args.code,
                state=text(r["mapped_state"]), measure=title,
                category=text(r["reported_measure_category_type_name"]),
                group=group, start=start, end=end,
                value=reported, suppression=suppression,
                caveat=r["caveat_footnotes"] or r["caveat"],
                dataset_note=r["data_set_caveat_footnotes"] or r["data_set_caveat"],
                proxy=r["proxy_reporting_unit_name"], peer_group=peer_group, peer_value=peer)


def indicator(result, args, start, end, skipped):
    rows = result["data"]
    info = result["pagination"]
    counts = {"starting_result_index", "results_returned", "total_results_available"}
    require(isinstance(rows, list) and all(type(info[key]) is int for key in counts)
            and info["starting_result_index"] == 1
            and info["results_returned"] == len(rows) == info["total_results_available"],
            "Incomplete extract or unexpected pagination")
    if not rows:
        require(set(result) == {"data", "pagination"} and set(info) == counts,
                "Unrecognised empty extract")
        return []
    category, measure, title = MEASURES[args.action]
    frequencies = code_counts(rows, "reported_measure_code")
    output = []
    scope = dict(reporting_unit_type_code="H", reporting_unit_code=args.code,
                 measure_category_code=category, measure_code=measure, measure_name=title,
                 data_period_type="FinancialYear", reporting_start_date=start, reporting_end_date=end)
    for pos, r in enumerate(rows, 1):
        # A conflicting scope can mean the server ignored a query parameter.
        if isinstance(r, dict):
            require(all(r[k] == v for k, v in scope.items() if k in r),
                    "Unexpected hospital, measure or period")
        try:
            require(isinstance(r, dict) and scope.keys() <= r.keys(), "Incomplete record")
            key = text(r["reported_measure_code"])
            require(frequencies[key] == 1, "Repeated indicator")
            row = indicator_row(r, args, title, start, end)
        except (ValueError, KeyError, TypeError):
            skip(skipped, r, pos, "reported_measure_name", "reported_measure_code")
            continue
        if plain(args.filter) in plain(row["group"]):
            output.append(row)
    if not output:
        require(not skipped, "Cannot verify a match in the partial indicator extract")
        raise Invalid("No matching group for this hospital and year. Omit --filter to list groups.")
    return output


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=4_000_000,
                                        accept="application/json,*/*", expect_json=True)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed the requested resource or parameters")
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields)


def run(argv):
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    search = commands.add_parser("search", help="Find a hospital name or code")
    search.add_argument("query")
    search.add_argument("--json", action="store_true")
    for name, (_, _, title) in MEASURES.items():
        cmd = commands.add_parser(name, help=title)
        cmd.add_argument("code", type=str.upper, help="AIHW hospital code")
        cmd.add_argument("--year", type=int, required=True, help="Financial year ending in June")
        cmd.add_argument("--filter", default=None, help="Substring of the reported group name")
        cmd.add_argument("--json", action="store_true")
    url = DIRECTORY
    today = datetime.now(timezone.utc).date()
    try:
        args = parser.parse_args(argv)
        if args.action == "search":
            term = plain(args.query)
            if not term:
                raise Invalid("Supply a hospital name or code")
        else:
            if args.filter is not None and not plain(args.filter):
                raise Invalid("Supply a group name or omit --filter")
            if not re.fullmatch("H[0-9]{4}", args.code):
                raise Invalid("Use the H code from search")
            if not 1901 <= args.year <= today.year or date(args.year, 6, 30) >= today:
                raise Invalid("Specify the end year of a completed July–June financial year")
            start, end = f"{args.year-1}-07-01", f"{args.year}-06-30"
            category, measure, _ = MEASURES[args.action]
            url = BASE + "flat-formatted-data-extract/" + category + "?" + urlencode(dict(
                skip=0, top=1000, measure_code=measure, reporting_unit_code=args.code,
                start_date=start, end_date=end))
        data = fetch(url)
        require("error" not in data and "errors" not in data, "AIHW service error")
        uploaded = datetime.fromisoformat(data["version_information"]["date_uploaded"]).date()
        require(-1 <= (today - uploaded).days, "Future MyHospitals upload")
        skipped = []
        result = data["result"]
        if args.action == "search":
            rows = directory(result, term, skipped)
            latest, count = uploaded.isoformat(), len(result)
        else:
            rows = indicator(result, args, start, end, skipped)
            latest, count = end if rows else None, len(result["data"])
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=latest)
        meta.update(uploaded=uploaded.isoformat(), matches=len(rows), source_count=count,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    paging_complete=True, scope="Historical AIHW data. Live waits unknown.")
        if not count:
            require(set(data) == {"result", "version_information"}, "Unrecognised empty AIHW reply")
            if args.action != "search":
                meta["requested_period_end"] = end
            meta["scope"] = "No entries listed. " + meta["scope"]
        if (today - uploaded).days > 400:
            meta["scope"] += " Upload over 400 days old. Data may be stale."
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER, licence=LICENCE))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Invalid MyHospitals response: {exc}",
                              provenance(url, OWNER, licence=LICENCE))


def main(argv):
    result = run(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], meta["source_url"], file=sys.stderr)
    else:
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print("{scope} Uploaded {uploaded} • {matches} matches of {source_count}".format(**meta))
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], "•", ", ".join(r["name"] for r in meta["skipped"]))
        for row in result["results"]:
            print()
            for key, value in row.items():
                if value is not None or key == "value":
                    print(key.replace("_", " ").capitalize(), "•", value if value is not None else "unknown")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
