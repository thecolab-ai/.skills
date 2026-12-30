#!/usr/bin/env python3
"""Read the number waiting at a participating NSW emergency department."""
import argparse
import json
import re
import sys
import unicodedata
import html
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SITE = "https://www.emergencywait.health.nsw.gov.au/"
API = "https://rted-web-external.citc.health.nsw.gov.au/api/"
HOSTS = ["www.emergencywait.health.nsw.gov.au", "rted-web-external.citc.health.nsw.gov.au"]
OWNER = "NSW Health"
LICENCE = "© State of New South Wales (NSW Health). See NSW Health copyright notice."
NOTE = ("Patients assessed by a triage nurse and waiting for treatment. "
        "No individual wait time or treatment order can be inferred.")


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


def unique_fields(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return record


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts=HOSTS, timeout=12, max_bytes=500_000,
        accept="application/json;odata=verbose", expect_json=True)
    target, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != target.scheme or actual.hostname != target.hostname
            or actual.path.removesuffix("/") != target.path.removesuffix("/")
            or parse_qsl(actual.query, keep_blank_values=True, strict_parsing=True)
            != parse_qsl(target.query, keep_blank_values=True, strict_parsing=True)):
        raise ValueError("Redirect changed the requested source or search parameters")
    return json.loads(body.decode("utf-8"), object_pairs_hook=unique_fields)


def now():
    return datetime.now(timezone.utc)


def search_term(query):
    # The API does literal punctuation matching, before our local comparison.
    term = html.unescape(query).replace("’", "'").replace("‘", "'")
    return term if plain(term) == term.casefold().replace("'", "") else plain(term)


def hospital(items, query, skipped, *, broadened=False):
    if not isinstance(items, list):
        raise ValueError("Unexpected hospital search response")
    matches = []
    for index, item in enumerate(items, 1):
        if not isinstance(item, dict):
            item = {}
        if item.get("type") == "postcode" and re.fullmatch(r"[0-9]{4}", str(item.get("postCode"))):
            continue
        name = item.get("hospitalName")
        if (item.get("type") != "hospital" or not isinstance(name, str) or not plain(name)
                or item.get("isReportingOnline") not in ("True", "False")
                or type(item.get("hospitalID")) is not int or item["hospitalID"] <= 0):
            skipped.append(name if isinstance(name, str) and name.strip() else f"suggestion {index}")
            continue
        if plain(query) in plain(name):
            matches.append(item)
    if not matches:
        if skipped or not broadened:
            raise ValueError("No verifiable hospital suggestions for the requested name")
        return None  # The initial empty search still stands.
    exact = [r for r in matches if plain(r["hospitalName"]) == plain(query)]
    if any(plain(query) == plain(name) if exact else plain(query) in plain(name) for name in skipped):
        raise ValueError("An unreadable suggestion also matches the requested hospital.")
    if len(exact or matches) != 1:
        raise Invalid("Ambiguous name. Use the full hospital name. Suggestions include "
                      + ", ".join(r["hospitalName"] for r in matches[:5]))
    match = (exact or matches)[0]
    if match["isReportingOnline"] != "True":
        raise Invalid("The selected hospital does not report online. Count unknown.")
    return match


def single(data, key, skipped):
    if not isinstance(data[key], list):
        raise ValueError("Unexpected " + key)
    rows = []
    for index, row in enumerate(data[key], 1):
        facility = row.get("facilityIdentifier") if isinstance(row, dict) else None
        if not isinstance(facility, str) or not facility.strip():
            name = row.get("hospitalName") if isinstance(row, dict) else None
            skipped.append(name if isinstance(name, str) and name else f"{key} row {index}")
            continue
        rows.append(row)
    if len(rows) != 1:
        raise ValueError("Missing or ambiguous " + key)
    return rows[0]


def extract(data, match, current, skipped):
    info = single(data, "hospitalDetails", skipped)
    wait = single(data, "waitingDetails", skipped)
    if (type(info["hospitalID"]) is not int or info["hospitalID"] != match["hospitalID"]
            or info["hospitalName"] != match["hospitalName"]
            or info["facilityIdentifier"] != wait["facilityIdentifier"]
            or not isinstance(info["districtName"], str) or not info["districtName"].strip()):
        raise ValueError("Inconsistent hospital identifiers")
    count, threshold = wait["waitCount"], wait["waitCountThreshold"]
    age = wait["totalDurationSinceLastUpdate"]
    if (not all(type(v) is int for v in (count, threshold, age))
            or not 0 <= count <= threshold or age < 0):
        raise ValueError("Unavailable, out-of-range count")
    raw = wait["lastUpdatedDate"]
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:]{8}(?:\.[0-9]+)?Z?", raw):
        raise ValueError("Unexpected update date")
    # NSW Health's page appends Z before displaying this field in local time.
    stamp = datetime.fromisoformat(raw.rstrip("Z")).replace(tzinfo=timezone.utc)
    if current - stamp < -timedelta(minutes=1):
        raise ValueError("Future update time")
    stale = age >= 120 or current - stamp >= timedelta(minutes=120)

    def field(key):
        value = info.get(key)
        return (value.strip() or None) if isinstance(value, str) else None

    return dict(hospital=info["hospitalName"], district=info["districtName"],
                address=field("address"), location=field("location"), postcode=field("postCode"), phone=field("phone"),
                waiting_after_triage=count, updated=stamp.astimezone(ZoneInfo("Australia/Sydney")).isoformat()), stale


def run(argv):
    parser = Parser(description=__doc__)
    parser.add_argument("hospital", help="Hospital name, e.g. Westmead Hospital")
    parser.add_argument("--json", action="store_true")
    url = SITE
    skipped = []
    try:
        query = parser.parse_args(argv).hospital.strip()
        term = search_term(query)
        if len(query) > 100 or not 3 <= len(term) <= 100 or not any(c.isalpha() for c in plain(query)):
            raise Invalid("Supply at least three characters of a hospital name")
        endpoint = API + "GetHospitalsPostcode?searchTerm="
        original_url = url = endpoint + quote(term, safe="")
        items = fetch(url)
        # One bounded retry for omitted apostrophes (e.g. St Vincents).
        # Never choose a hospital on the shorter fragment alone.
        fragment = re.search(r"\b([a-z]{3,})s\b", plain(query))
        broadened = items == [] and fragment is not None
        if broadened:
            url = endpoint + quote(fragment[1], safe="")
            items = fetch(url)
        match = None if items == [] else hospital(items, query, skipped, broadened=broadened)
        if match is None:
            meta = provenance(original_url, OWNER, licence=LICENCE)
            meta.update(source_page=SITE, total=0, paging_complete=True, scope="No hospital suggestions listed. Waiting counts are unknown.")
            return result_envelope([], meta)
        # Withhold counts across the board if an active outage could affect them.
        clock = now().isoformat(timespec="milliseconds").replace("+00:00", "Z")
        active = f"(nswEndTime gt '{clock}') and (nswDisplayTime lt '{clock}')"
        url = SITE + "_api/web/lists/getbytitle('Outages')/items?$filter=" + quote(active)
        notice = fetch(url)
        if not isinstance(notice, dict) or set(notice) != {"d"}:
            raise ValueError("Unverified outage response")
        outages = notice["d"]
        if set(outages) != {"results"} or outages["results"] != []:
            raise ValueError("Active outage or unverified outage list. Check the original NSW site.")
        url = API + "GetHospitalDetails/" + str(match["hospitalID"])
        result, stale = extract(fetch(url), match, now(), skipped)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=result["updated"])
        scope = NOTE
        if stale:
            scope = "Historical count only. Update at least two hours old. Current count unknown. " + scope
        if skipped:
            scope = f"Skipped {len(skipped)} invalid records: {', '.join(skipped)}. " + scope
        meta.update(source_page=SITE, total=1, paging_complete=True, scope=scope,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        return result_envelope([result], meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER, licence=LICENCE))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Sydney time zone data required", provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {str(exc).rstrip('.')}. NSW Health may require an Australian connection.",
                              provenance(url, OWNER, licence=LICENCE), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError) as exc:
        warning = f" Skipped {len(skipped)} records: {', '.join(skipped)}." if skipped else ""
        return error_envelope(6, f"ED count unknown: {exc}{warning}", provenance(url, OWNER, licence=LICENCE))


def main(argv):
    result = run(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], SITE, file=sys.stderr)
    else:
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        if not result["results"]:
            print(meta["scope"])
            return 0
        print("{hospital} • {district} • {updated} Sydney time".format(**result["results"][0]))
        row = result["results"][0]
        address = ", ".join(filter(None, (row["address"], row["location"], row["postcode"])))
        if address or row["phone"]:
            print(" | ".join(filter(None, (address, row["phone"]))))
        if meta["scope"] != NOTE:
            print(meta["scope"].removesuffix(NOTE))
        print(result["results"][0]["waiting_after_triage"], NOTE[0].lower() + NOTE[1:])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
