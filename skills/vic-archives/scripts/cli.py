#!/usr/bin/env python3
"""Find open digitised Victorian records by catalogue phrase for non-commercial research."""
import argparse
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "api.prov.vic.gov.au"
API = f"https://{HOST}/search/query"
OWNER = "Public Record Office Victoria"
LICENCE = "CC BY-NC (API, non-commercial only). Check item rights separately."
FIELDS = ("title,identifier.PROV_ACM.id,identifier.PID.id,iiif-manifest,is_part_of_series.title,"
          "date_range,date_range.not_described,rights_status,access_restriction,status,record_form")
SIZE = 10


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def query(phrase):
    if (not re.fullmatch(r"[\w .,'’&()-]{1,120}", phrase) or not any(c.isalnum() for c in phrase)):
        raise Invalid("Enter 1 to 120 characters of plain catalogue text without query operators")
    return (f'(text:"{phrase}") AND (iiif-manifest:(*)) AND (rights_status:"Open") '
            'AND (access_restriction:"No") AND (status:"Published")')


def required(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Missing PROV record field")
    return value


def labels(values):
    if values is None:
        return None
    if not isinstance(values, list):
        raise ValueError("Unexpected PROV field type")
    return [required(x) for x in values] or None


def record(doc):
    if (not isinstance(doc, dict) or doc["rights_status"] != ["Open"]
            or doc["access_restriction"] != "No" or doc["status"] != "Published"):
        raise ValueError("Unexpected record access or publication status")
    link = required(doc["iiif-manifest"])
    if not re.fullmatch(r"https://images\.prov\.vic\.gov\.au/manifests/[A-Za-z0-9_./%-]+/manifest\.json", link):
        raise ValueError("Unrecognised IIIF manifest link")
    ranges = labels(doc.get("date_range"))
    if doc.get("date_range.not_described") or any("1753" in x or "3000" in x for x in ranges or []):
        ranges = None
    return dict(title=required(doc["title"]), reference=required(doc["identifier.PROV_ACM.id"]),
                pid=required(doc["identifier.PID.id"]), series=labels(doc.get("is_part_of_series.title")),
                date_ranges=ranges, form=labels(doc.get("record_form")), manifest_url=link)


def parse(data, q, offset):
    header = data["responseHeader"]
    if (data.get("error") or data.get("errors") or header["status"] != 0 or header.get("partialResults", False) is not False
            or header["params"]["q"] != q):
        raise ValueError("Incomplete or unexpected search response")
    result = data["response"]
    total, docs = result["numFound"], result["docs"]
    if (type(total) is not int or total < 0 or result["start"] != offset
            or result.get("numFoundExact", True) is not True or not isinstance(docs, list)
            or len(docs) != min(SIZE, max(0, total - offset))):
        raise ValueError("Incorrect page, uncertain total or truncated search")
    if offset and total and not docs:
        raise Invalid(f"Page outside {total} matches")
    rows = [record(doc) for doc in docs]
    if len({r["pid"] for r in rows}) != len(rows):
        raise ValueError("Duplicate record on page")
    return total, rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("phrase")
    parser.add_argument("--page", type=int, default=1, help="one-based page of ten results")
    parser.add_argument("--json", action="store_true")
    url = API
    try:
        args = parser.parse_args(argv)
        if not 1 <= args.page <= 1000:
            raise Invalid("Choose page 1 to 1000")
        q = query(args.phrase.strip())
        offset = (args.page - 1) * SIZE
        url = API + "?" + urlencode(dict(wt="json", q=q, fl=FIELDS, rows=SIZE, start=offset))
        data = empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts=[HOST], timeout=12, max_bytes=500_000, same_page=True))
        total, rows = parse(data, q, offset)
    except (ValueError, KeyError, TypeError, AttributeError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        message = f"PROV records unknown: {exc}"
        if code == 4:
            message = f"Network error: {exc}. Some cloud connections are refused. Respect rate limits."
        elif code == 5:
            message = f"Network error: {exc}"
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER, licence=LICENCE),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code

    meta = provenance(url, OWNER, licence=LICENCE)
    meta.update(page=args.page, returned=len(rows), total=total, paging_complete=len(rows) == total,
                has_more=offset + len(rows) < total, latest_data=None,
                scope="One page of open published records with manifests. Index date unknown.")
    if not rows:
        meta["scope"] += " No matching open digitised records. Other holdings were not searched."
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(f"{OWNER} | {LICENCE}")
        print(f"Page {args.page}, {len(rows)} of {total} matches | {meta['scope']}")
        for r in rows:
            print(r["reference"], r["title"], " / ".join(r["series"] or ["Series unknown"]),
                  " / ".join(r["date_ranges"] or ["Dates unknown"]), r["manifest_url"], sep=" | ")
        print(f"{url} retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
