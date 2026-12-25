#!/usr/bin/env python3
"""Search ARC grants or get the funding record for a project code."""
import argparse
import math
import json
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote_plus, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

URL = "https://dataportal.arc.gov.au/NCGP/API/grants"
OWNER = "Australian Research Council"
NOTICE = ("Undated portal. Funding in AUD, not payments. Commencement year is scheduled. "
          "Missing amounts and dates are unknown.")
CODE = r"[A-Za-z0-9][A-Za-z0-9-]*(?:/[A-Za-z0-9-]+)*"
SIZE = 20


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def label(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Missing or invalid label")
    return value.strip()


def amount(value):
    if value is not None and (type(value) not in (int, float) or not math.isfinite(value) or value < 0):
        raise ValueError("Unexpected funding value")
    return value


def calendar_date(value):
    return date.fromisoformat(value).isoformat() if value not in (None, "") else None


def grant(item, code=None):
    a = item["attributes"]
    gid = label(item["id"])
    year = a["funding-commencement-year"]
    if (item["type"] != ("grant-details" if code else "grants") or not re.fullmatch(CODE, gid)
            or gid != a["code"] or (code and gid != code) or type(year) is not int or not 2001 <= year < 2100):
        raise ValueError("Unexpected grant ID, year or record type")
    org = a["announcement-administering-organisation" if code else "announcement-admin-organisation"]
    row = dict(code=gid, scheme=label(a["scheme-name"]), grant_status=label(a["grant-status"]),
               funding_commencement_year=year, announced_organisation=label(org) if org is not None else None,
               announced_aud=amount(a["funding-at-announcement" if code else "announced-funding-amount"]),
               url=URL + "/" + quote(gid, safe=""))
    if code:
        current = a["administering-organisation"]
        row.update(current_aud=amount(a["funding-current"]),
                   current_organisation=label(current) if current is not None else None,
                   project_start=calendar_date(a["project-start-date"]),
                   anticipated_end=calendar_date(a["anticipated-end-date"]))
    return row


def search(doc, query, page, meta):
    info, data = doc["meta"], doc["data"]
    total, pages = info["total-size"], info["total-pages"]
    if (not isinstance(data, list) or type(total) is not int or total < 0 or pages != (total + SIZE - 1) // SIZE
            or info["requested-page-number"] != page or info["requested-page-size"] != SIZE
            or not info["search-description"]["ast"]):
        raise ValueError("Unexpected search or paging metadata")
    params = parse_qs(urlsplit(doc["links"]["self"]).query)
    if unquote_plus(params["filter"][0]) != query:
        raise ValueError("Query echo mismatch")
    if page > max(1, pages):
        if data:
            raise ValueError("Inconsistent result count")
        raise InputError("Page beyond results")
    if len(data) != min(SIZE, total - SIZE * (page - 1)) or len(data) != info["actual-page-size"]:
        raise ValueError("Incomplete grant page")
    rows = [grant(item) for item in data]
    if len({r["code"] for r in rows}) != len(rows):
        raise ValueError("Duplicate grants on page")
    meta.update(total=total, page=page, pages=pages, next_page=page + 1 if page < pages else None,
                paging_complete=page >= pages, query=query)
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--code", help="ARC project code for full funding fields")
    group.add_argument("--search", help="plain topic words for announced funding")
    parser.add_argument("--page", type=int, help="1-based search page")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.code is not None:
            code = args.code.strip().upper()
            if args.page is not None or len(code) > 40 or not re.fullmatch(CODE, code):
                raise InputError("Supply one project code without a page")
            url += "/" + quote(code, safe="")
        else:
            query = args.search.strip()
            page = args.page if args.page is not None else 1
            if page < 1 or not re.fullmatch(r"[\w][\w -]{0,99}", query):
                raise InputError("Supply plain topic words and a positive page")
            url += "?" + urlencode({"page[number]": page, "page[size]": SIZE, "filter": query})
        doc = empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={"dataportal.arc.gov.au"}, timeout=16, max_bytes=1300000, same_page=True))
        meta = provenance(url, OWNER, licence="CC BY-NC-ND 4.0 with exclusions")
        if doc.get("errors") or doc.get("error"):
            raise ValueError("The source reports an error with its reply")
        if args.code is not None:
            rows = [grant(doc["data"], code)]
            meta.update(total=1, paging_complete=True)
        else:
            rows = search(doc, query, page, meta)
        meta.update(latest_data=None, returned=len(rows), notice=NOTICE)
        if not rows:
            meta["notice"] += " No matching grants listed in this source."
        return result_envelope(rows, meta)
    except InputError as exc:
        error, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        error = 4 if isinstance(exc, nzfetch.Blocked) else 2 if not exc.limited and exc.status == (400 if args.code is None else 404) else 5
        return error_envelope(error, f"ARC request failed: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        error, message = 6, f"Cannot verify ARC grant response: {exc}"
    return error_envelope(error, message, provenance(url, OWNER))


def main(argv):
    result = lookup(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} • {meta['source_url']} • retrieved {meta['retrieved_at']}\n{meta['notice']}")
        if "page" in meta:
            print(f"{meta['returned']} of {meta['total']}, page {meta['page']} of {meta['pages']}. "
                  "Use --code to check current funding.")
        for row in result["results"]:
            print(row["code"], row["scheme"], row["funding_commencement_year"], row["grant_status"], sep=" | ")
            for key, value in row.items():
                if key not in ("code", "scheme", "funding_commencement_year", "grant_status"):
                    print(" ", key.replace("_", " "), value if value is not None else "unknown")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
