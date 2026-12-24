#!/usr/bin/env python3
"""Read published Brisbane Council Cabs patterns, one-way fares and notices."""
from __future__ import annotations

import argparse
import json
import sys
import html
import re
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/council-cabs-schedule"
PUBLISHER = "Brisbane City Council"
LICENCE = "© Brisbane City Council, CC BY 4.0 with exceptions"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


EXPORT = (SOURCE_URL + "/exports/json?select=suburb,notes,destination,day,one_way_fare_in_dollars,"
          "suburb_list,destination_list&limit=-1")
SERVICE = "https://www.brisbane.qld.gov.au/transport-and-parking/public-transport/council-cabs"
SCOPE = ("Recurring open data schedule only. Fares are one way in AUD. Dates and times in Brisbane "
         "(AEST, UTC+10). Read dated exceptions alongside the general holiday rule. "
         "Notice page update time and actual operation on any given day unknown.")


def normal(value):
    return " ".join(value.casefold().split())


def required(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Missing or corrupt text")
    return " ".join(value.split())


def notices(page):
    if "<title>Council Cabs | Brisbane City Council</title>" not in page or "</html>" not in page:
        raise ValueError("Missing or incomplete service page")
    fare, = re.findall(r"<p>Each one-way trip costs between \$([0-9.]+) and \$([0-9.]+),", page)
    banners = []
    for part in page.split('class="cmp-info-banner"')[1:]:
        description = re.search(r'<div class="cmp-teaser__description">(.*?)</div>', part, re.S)
        if not description or "<div" in description[1]:
            raise ValueError("Changed Council Cabs notice")
        body = description[1]
        if body.count("<li>") != body.count("</li>") or body.count("<p>") != body.count("</p>"):
            raise ValueError("Incomplete Council Cabs notice")
        # Keep each nested booking deadline alongside its day.
        body = re.sub(r"</?(?:li|p|ul)>", " ", body)
        banners.append(required(html.unescape(re.sub(r"<[^>]*>", "", body))))
    if (len(banners) < 2 or not any("public holidays" in b for b in banners)
            or page.count("public holiday service changes</b>") != sum(b.count("public holiday service changes") for b in banners)):
        raise ValueError("Could not verify holiday notices")
    return banners, tuple(map(float, fare))


def record(row, limits):
    suburb = required(row["suburb"])
    notes = required(row["notes"]) if row["notes"] is not None else None
    if not required(row["suburb_list"]).endswith(", " + suburb):
        raise ValueError("Conflicting suburb labels")
    fare = row["one_way_fare_in_dollars"]
    if row["destination"] is None:
        if not (notes and notes.startswith("See ") and row["destination_list"] == ","
                and row["day"] is None and fare is None):
            raise ValueError("Incomplete route")
        return dict(suburb=suburb, notes=notes, destination=None, day=None, one_way_aud=None,
                    see_suburb=notes[4:])
    destination = required(row["destination"])
    if not required(row["destination_list"]).endswith(", " + destination):
        raise ValueError("Conflicting destination labels")
    if type(fare) not in (int, float) or not limits[0] <= fare <= limits[1] or round(fare, 2) != fare:
        raise ValueError("Missing fare or outside the council range")
    return dict(suburb=suburb, notes=notes, destination=destination, day=required(row["day"]),
                one_way_aud=fare, see_suburb=None)


def fetch(url):
    return nzfetch.fetch_json(url, allowed_hosts={"data.brisbane.qld.gov.au"}, timeout=12, max_bytes=1000000)


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--suburb", help="Exact origin suburb name")
    parser.add_argument("--destination", help="Substring of the destination")
    parser.add_argument("--json", action="store_true")
    url = SOURCE_URL
    try:
        args = parser.parse_args(argv)
        if any(v is not None and not v.strip() for v in (args.suburb, args.destination)):
            raise InputError("Supply non-blank filters or omit them")
        origin, dest = normal(args.suburb or ""), normal(args.destination or "")
        dataset = fetch(url)
        info = dataset["metas"]["default"]
        if (dataset["dataset_id"] != "council-cabs-schedule" or info["publisher"] != PUBLISHER
                or info["license"] != "CC BY 4.0" or info["title"] != "Council Cabs schedule"):
            raise ValueError("Unexpected council dataset, publisher or licence")
        stamp = required(info["modified"])
        modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        now = datetime.now(timezone.utc)
        if not modified.tzinfo or modified > now:
            raise ValueError("Invalid dataset modification time")
        url = EXPORT
        raw = fetch(url)
        if not isinstance(raw, list) or not raw or len(raw) != int(info["records_count"]):
            raise ValueError("Empty or incomplete council schedule export")
        url = SERVICE
        page = nzfetch.fetch_text(url, allowed_hosts={"www.brisbane.qld.gov.au"}, timeout=12, max_bytes=1000000)
        banners, limits = notices(page)
        rows, skipped = [], []
        for i, item in enumerate(raw, 1):
            try:
                rows.append(record(item, limits))
            except (TypeError, KeyError, ValueError) as exc:
                name = item.get("suburb") if isinstance(item, dict) else None
                skipped.append(dict(row=i, suburb=name if isinstance(name, str) else None, reason=str(exc)))
        if len({tuple(r.values()) for r in rows}) != len(rows):
            raise ValueError("Duplicate schedule rows")
        matches = [r for r in rows if (not origin or normal(r["suburb"]) == origin)
                   and dest in normal(r["destination"] or "")]
        if not matches:
            if skipped:
                raise ValueError("No verifiable match in incomplete schedule")
            raise InputError("No matching entry. Check the suburb spelling or omit the destination.")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE, latest_data=stamp)
        scope = SCOPE
        if (now - modified).days > 365:
            scope += " Schedule dataset over a year old. Current days and fares unconfirmed."
        meta.update(export_url=EXPORT, service_url=SERVICE, notices=banners, scope=scope,
                    total=len(raw), returned=len(matches), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        return result_envelope(matches, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, PUBLISHER, licence=LICENCE), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify Council Cabs data: {exc}"
    return error_envelope(code, message, provenance(url, PUBLISHER, licence=LICENCE))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(LICENCE, m["source_url"])
        print(m["returned"], "of", m["total"], "entries. Modified", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["scope"])
        print(m["service_url"], *m["notices"], sep="\n")
        for skipped in m["skipped"]:
            print("Partial. Skipped row", skipped["row"], skipped["suburb"], skipped["reason"])
        for r in data["results"]:
            print(r["suburb"], r["notes"] or "", end=" | ")
            if r["see_suburb"]:
                print("Cross-reference only")
            else:
                print(r["destination"], r["day"], f"${r['one_way_aud']:.2f}", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
