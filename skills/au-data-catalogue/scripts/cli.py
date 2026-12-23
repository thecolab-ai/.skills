#!/usr/bin/env python3
"""Find public Data.gov.au catalogue records and their listed resources."""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

URL = "https://data.gov.au/data/api/3/action/package_search"
TERMS = "Data.gov.au terms https://data.gov.au/about#terms-of-use (check each dataset separately)"
NOTE = ("Metadata timestamps are as supplied, with no assumed time zone. "
        "Dataset currency and resource availability are unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def label(value):
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise ValueError("Missing or invalid catalogue label")
    return value.strip()


def resource_record(resource, dataset_url):
    rid = label(resource["id"])
    if resource["state"] != "active" or not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", rid):
        raise ValueError("Inactive or malformed resource")
    return {"name": label(resource.get("name") or "unknown"),
            "format": label(resource.get("format") or "unknown"),
            "resource_url": f"{dataset_url}/resource/{rid}"}


def dataset_record(package):
    slug = label(package["name"])
    if (package["private"] is not False or package["state"] != "active"
            or not re.fullmatch(r"[a-z0-9_-]+", slug)):
        raise ValueError("Expected an active public dataset")
    url = f"https://data.gov.au/data/dataset/{slug}"
    count, resources = package["num_resources"], package["resources"]
    if type(count) is not int or not isinstance(resources, list) or len(resources) != count:
        raise ValueError("Incomplete resource list")
    if len({r["id"] for r in resources}) != count:
        raise ValueError("Duplicate resource IDs")
    modified = label(package["metadata_modified"])
    if "T" not in modified:
        raise ValueError("Missing catalogue timestamp")
    datetime.fromisoformat(modified.replace("Z", "+00:00"))
    return {"title": label(package["title"]), "dataset_url": url,
            "organisation": label(package["organization"]["title"]),
            "metadata_modified": modified,
            "licence": label(package.get("license_title") or "unknown"),
            "resource_count": count, "resources_complete": count <= 5,
            "resources": [resource_record(r, url) for r in resources[:5]]}


def parse_page(payload, start, limit):
    if payload["success"] is not True:
        raise ValueError("CKAN reported an unsuccessful search")
    total, packages = payload["result"]["count"], payload["result"]["results"]
    if type(total) is not int or total < 0 or not isinstance(packages, list):
        raise ValueError("Missing CKAN count or records")
    if len(packages) != max(0, min(limit, total - start)):
        raise ValueError("Incomplete CKAN page or mismatched count")
    if not packages:
        raise InputError(f"No records at offset {start} ({total} reported matches)")
    records = [dataset_record(package) for package in packages]
    if len({r["dataset_url"] for r in records}) != len(records):
        raise ValueError("Repeated dataset in page")
    end = start + len(records)
    return records, {"offset": start, "total": total, "returned": len(records),
                     "next_offset": end if end < total else None, "last_page": end == total,
                     "complete": start == 0 and end == total, "note": NOTE}


def lookup(argv):
    parser = Parser(description=__doc__)
    cmd = parser.add_subparsers(dest="command", required=True).add_parser("search", help="find public datasets")
    cmd.add_argument("topic", help="words to search for")
    cmd.add_argument("--limit", type=int, default=5, help="1 to 10 datasets per request")
    cmd.add_argument("--offset", type=int, default=0, help="zero-based first match")
    cmd.add_argument("--json", action="store_true", help="machine-readable output")
    url = URL
    try:
        args = parser.parse_args(argv)
        term = " ".join(args.topic.split())
        if not re.fullmatch(r"[^\W_][\w -]{0,119}", term):
            raise InputError("Supply 1–120 letters, digits, spaces, underscores or hyphens, starting with a letter or digit")
        if not (1 <= args.limit <= 10 and 0 <= args.offset < 2**31):
            raise InputError("Use --limit 1–10 and a non-negative 32-bit --offset")
        url += "?" + urlencode({"q": term, "rows": args.limit, "start": args.offset})
        payload = nzfetch.fetch_json(url, timeout=10, allowed_hosts={"data.gov.au"}, max_bytes=4_000_000)
        records, paging = parse_page(payload, args.offset, args.limit)
        return result_envelope(records, {**provenance(url, "Data.gov.au", licence=TERMS), **paging})
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.UnexpectedReply:
        code, message = 6, "Invalid JSON from Data.gov.au"
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, "Data.gov.au", licence=TERMS),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Invalid CKAN response: {exc}"
    return error_envelope(code, message, provenance(url, "Data.gov.au", licence=TERMS))


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
        if "retry_after" in error:
            print("Retry-After", error["retry_after"], file=sys.stderr)
    else:
        meta = result["meta"]
        print("Data.gov.au | {source_url} | retrieved {retrieved_at}".format(**meta))
        print("{returned} of {total} matches, offset {offset}.".format(**meta),
              "Last page." if meta["last_page"] else f"Next --offset {meta['next_offset']}")
        print(NOTE)
        for row in result["results"]:
            print("\n{title} | {organisation}\n{dataset_url}\nMetadata updated {metadata_modified} "
                  "| licence {licence}".format(**row))
            print(f"Showing {len(row['resources'])} of {row['resource_count']} resources")
            for resource in row["resources"]:
                print("  {format} | {name} | {resource_url}".format(**resource))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
