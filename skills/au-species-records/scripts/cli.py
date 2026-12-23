#!/usr/bin/env python3
"""Read Australian occurrence counts for a scientific name and event year."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

API = "https://biocache-ws.ala.org.au/ws/occurrences/search"
OWNER = "Atlas of Living Australia"
FACETS = ("state", "taxon_name", "data_resource", "license")
SCOPE = ("Australian occurrence records only. Counts may include duplicates and historical "
         "specimens. They cannot establish population or absence. Coverage and indexing vary.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def filters(name, year):
    return {"q": [f'taxon_name:"{name}"'], "fq": [f"year:{year}", 'country:"Australia"']}


def parse(data, name, year, meta):
    if (data["status"] != "OK" or data["pageSize"] != 0 or data["startIndex"] != 0
            or data.get("next") or data["occurrences"]):
        raise ValueError("Unexpected occurrence snapshot")
    query = parse_qs(data["query"].lstrip("?"))
    for key, values in filters(name, year).items():
        if sorted(query[key]) != sorted(values):
            raise ValueError("Source query does not match request")
    total = data["totalRecords"]
    if type(total) is not int or total < 0:
        raise ValueError("Invalid record count")
    if not total:
        raise InputError("No matching records. Check the scientific name and year. Presence unknown.")
    groups = {}
    for facet in data["facetResults"]:
        field = facet["fieldName"]
        if field in groups or field not in FACETS:
            raise ValueError("Repeated or unexpected facet")
        counts = {}
        for entry in facet["fieldResult"]:
            label, count = entry["label"], entry["count"]
            if (not isinstance(label, str) or not label.strip() or label in counts
                    or type(count) is not int or count < 0):
                raise ValueError("Invalid facet label or count")
            counts[label] = count
        if sum(counts.values()) != total:
            raise ValueError(f"Incomplete or inconsistent {field} counts")
        groups[field] = counts
    if groups.keys() != set(FACETS):
        raise ValueError("Missing summary fields")
    if len(groups["taxon_name"]) != 1 or next(iter(groups["taxon_name"])).casefold() != name.casefold():
        raise ValueError("Scientific name was not matched exactly")
    rows = [{"state": state, "records": n} for state, n in groups["state"].items()]
    meta.update(scientific_name=next(iter(groups["taxon_name"])), latest_data=str(year),
                total_records=total, returned=len(rows), paging_complete=True,
                datasets=groups["data_resource"], licence_counts=groups["license"], scope=SCOPE)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("name", help="quoted scientific name, e.g. Phascolarctos cinereus")
    parser.add_argument("--year", type=int, required=True, help="event year, four digits")
    parser.add_argument("--json", action="store_true")
    url = API
    try:
        args = parser.parse_args(argv)
        name = " ".join(args.name.split())
        if not re.fullmatch(r"[A-Za-z][A-Za-z-]+(?: [A-Za-z][A-Za-z-]+){1,2}", name):
            raise InputError("Expected two or three scientific name words without authorship")
        if not 1000 <= args.year <= datetime.now(timezone(timedelta(hours=11))).year:
            raise InputError("Expected a four-digit year up to the current year")
        params = filters(name, args.year)
        params.update(facets=FACETS, flimit=500, pageSize=0)
        url += "?" + urlencode(params, doseq=True)
        raw = nzfetch.fetch_json(url, allowed_hosts={"biocache-ws.ala.org.au"}, timeout=12, max_bytes=1_000_000)
        meta = provenance(url, OWNER, licence="Varies by dataset. Check provider terms before reuse.")
        data = parse(raw, name, args.year, meta)
    except InputError as exc:
        data = error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        data = error_envelope(code, f"source request failed: {exc}", provenance(url, OWNER),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        data = error_envelope(6, f"Unusable Atlas response. {exc}", provenance(url, OWNER))
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], url, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, url, "retrieved", meta["retrieved_at"])
        print(f"{meta['scientific_name']} · {args.year} · {meta['total_records']} records · full aggregate")
        print(SCOPE)
        for row in data["results"]:
            print(row["state"], row["records"])
        print(meta["licence"])
        for key in ("datasets", "licence_counts"):
            print(key, ", ".join(f"{label} ({count})" for label, count in meta[key].items()))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
