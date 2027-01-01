#!/usr/bin/env python3
"""Read licence entries in the public NZ plumbing, gasfitting and drainlaying register."""
import argparse
import html
import json
import re
import sys
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime
from http.client import HTTPException
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Plumbers, Gasfitters and Drainlayers Board"
HOST = "pgdb-api.pgdb.co.nz"
SEARCH = "https://" + HOST + "/v1/Search/PublicRegister"
SIZE = 20
NOTICE = ("Register update date unknown. Registration does not confirm a current licence. "
          "Licence listings can include pending entries. Check the public register for identity, "
          "conditions, supervision, suspensions, endorsements and history before relying on any entry.")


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


def name_query(value):
    # PGDB indexes straight and curly apostrophes separately. Retain the
    # requested spelling and check the other one independently.
    name = " ".join(value.split())
    # A single apostrophe at either edge can be part of a name fragment.
    if name[:1] + name[-1:] in ('""', "“”", "‘’", "''"):
        name = name[1:-1].strip()
    name = re.sub("[‘ʻʼ`´]", "'", name)
    name = re.sub(r"\s*[-‐‑‒–—―−]\s*", "-", name)
    name = "".join(c for c in unicodedata.normalize("NFD", name) if not unicodedata.combining(c))
    if not name.isprintable() or not any(c.isalpha() for c in name) or any(c in name for c in "%*_"):
        raise InputError("Supply a name without wildcards")
    return name


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Invalid PGDB field")
    return " ".join(value.split())


def date_label(value):
    return datetime.fromisoformat(text(value)).date().isoformat()


def flag(value):
    if value is not None and not isinstance(value, str):
        raise ValueError("Unexpected PGDB condition format")
    return bool(value and value.strip())


def licence(item, today):
    start, end = date_label(item["startDate"]), date_label(item["expiryDate"])
    if start > end:
        raise ValueError("Reversed licence dates")
    if item["licenceStatusCode"] not in ("ACTV", "RDYP", "RPNT", "PEND"):
        raise ValueError("Unrecognised current licence status. Check PGDB directly.")
    # Mirror the public detail panel. Never treat a date range as a licence decision.
    supervision = item["supervision"]
    if supervision is not None and not isinstance(supervision, dict):
        raise ValueError("Unexpected supervision format")
    code = text(item["licenceTypeCode"])
    note = None
    if supervision is not None and supervision["supervisor"] is not None:
        note = "Currently supervised"
    elif code not in {"CD", "CG", "CP", "GE53", "GE56", "GE57", "EMPL"}:
        note = "Inactive pending supervision approval"
    return dict(licence_class=text(item["licenceTypeName"]), start=start, expiry=end,
                status_code=item["licenceStatusCode"],
                status_name=text(item["licenceStatusName"]) if item.get("licenceStatusName") else None,
                suspension_start=date_label(item["suspensionStartDate"]) if item.get("suspensionStartDate") else None,
                suspension_end=date_label(item["suspensionEndDate"]) if item.get("suspensionEndDate") else None,
                pending=item["licenceStatusCode"] == "PEND", supervision_note=note,
                conditions_listed=flag(item["licenceConditions"]),
                suspension_conditions_listed=flag(item["suspensionReason"]),
                outside_listed_dates=not start <= today <= end)


def record(row, today):
    number = row["registrationNumber"]
    if type(number) is not int or number < 1 or row["contactType"] not in ("P", "E"):
        raise ValueError("Invalid register number or contact type")
    if not isinstance(row["registrations"], list) or not isinstance(row["licences"], list):
        raise ValueError("Missing registration or licence listing")
    registrations = None
    if row["contactType"] == "P":
        registrations = [dict(registration_class=text(r["registrationTypeName"]),
                              registered=date_label(r["registeredDate"]), conditions_listed=flag(r["conditions"]))
                         for r in row["registrations"] if text(r["registrationStatusCode"]) == "ACTV"]
    return dict(number=number, name=text(row["fullName"]), registrations=registrations,
                licences=[licence(item, today) for item in row["licences"]])


def fetch(url):
    # fetch_bytes discards HTTP status. PGDB uses 204 for both a miss and a page past the end.
    opener = urllib.request.build_opener(nzfetch._AllowlistRedirectHandler(frozenset({HOST})))
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with opener.open(request, timeout=15) as response:
            verify_url(url, response.geturl())
            raw = nzfetch._read_response_limited(response, 1_000_000)
            if response.status == 204:
                wait = response.headers.get("Retry-After")
                if wait:
                    raise nzfetch.RateLimited("PGDB asked to retry later", retry_after=wait)
                if raw or response.headers.get("Content-Length", "0") != "0":
                    raise ValueError("Inconsistent PGDB no-content response")
                return None
            if response.status != 200:
                raise ValueError("Unexpected register response status")
            raw = nzfetch._decompress(raw, response.headers.get("Content-Encoding"), 1_000_000)
            body = raw.decode("utf-8-sig")
            if nzfetch._looks_like_challenge(body, response.headers.get("Content-Type", "")):
                raise nzfetch.Blocked("PGDB access blocked")
            return body
    except urllib.error.HTTPError as exc:
        error = nzfetch.Blocked if exc.code in (403, 406, 429, 451) else nzfetch.FetchError
        failure = error(f"HTTP {exc.code} from PGDB")
        failure.retry_after = (exc.headers or {}).get("Retry-After")
        raise failure from exc
    except (OSError, HTTPException) as exc:
        raise nzfetch.FetchError("PGDB request failed") from exc


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def parse(body, number, page, info, today, term=None):
    if body is None:
        if page != 1:
            raise InputError("No matching results on this page. Licence unknown.")
        info.update(page=page, total=0, returned=0, paging_complete=True, next_page=None,
                    skipped=[], skipped_count=0, partial=False, count_discrepancy=0, register_updated=None,
                    notice="None listed. Registration and licence status unknown. " + NOTICE)
        return result_envelope([], info)
    if not body.strip():
        raise ValueError("PGDB returned no content. Check the search and page. Licence unknown.")
    data = json.loads(body, object_pairs_hook=unique_fields)
    items, total = data["publicRegisterContacts"], data["totalCount"]
    if type(total) is not int or total < 0 or not isinstance(items, list):
        raise ValueError("Invalid register count")
    offset = (page - 1) * SIZE
    if page > 1 and offset >= total and not items:
        raise InputError("No matching results on this page. Licence unknown.")
    if not total:
        raise ValueError("Unverified zero count in PGDB response")
    expected = min(SIZE, total - offset)
    if not items or len(items) > expected:
        raise ValueError("Incomplete or inconsistent register page")
    rows, skipped = [], []
    seen = set()
    words = plain(term).split()
    for pos, item in enumerate(items, 1):
        identifier = item.get("registrationNumber") if isinstance(item, dict) else None
        if type(identifier) is int and identifier > 0:
            if identifier in seen:
                raise ValueError("Repeated register number")
            seen.add(identifier)
        try:
            row = record(item, today)
        except (ValueError, KeyError, TypeError):
            skipped.append(f"number {identifier}" if type(identifier) is int else f"page {page} entry {pos}")
            continue
        name = plain(row["name"])
        if not all(word in name for word in words):
            raise ValueError("PGDB did not confirm the requested name")
        rows.append(row)
    info.update(skipped=skipped, skipped_count=len(skipped), partial=total != len(rows))
    if not rows:
        raise ValueError("No verifiable contacts on the register page")
    if number and (total != 1 or len(rows) != 1 or rows[0]["number"] != number):
        raise ValueError("PGDB did not confirm the requested number")
    discrepancy = expected - len(items)
    prefix = ""
    if discrepancy:
        prefix = (f"Count discrepancy: source reported {total} total matches (expected {expected} on page {page}) "
                  f"but returned {len(items)}. ")
    elif total > len(rows):
        prefix = "Partial results. "
    if skipped:
        prefix += f"Skipped {len(skipped)} unreadable contacts: " + ", ".join(skipped) + ". "
    info.update(page=page, total=total, returned=len(rows), paging_complete=total == len(rows),
                next_page=page + 1 if offset + SIZE < total else None,
                count_discrepancy=discrepancy, register_updated=None,
                notice=prefix + NOTICE)
    return result_envelope(rows, info)


def verify_url(url, final):
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc != HOST
            or actual.path.removesuffix("/") != requested.path
            or sorted(parse_qsl(actual.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(requested.query, keep_blank_values=True))):
        raise ValueError("Unexpected redirect or changed search parameters")


def run(argv):
    info = provenance(SEARCH, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--name", help="Name or name fragment")
    group.add_argument("--number", help="PGDB licence number")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.page < 1:
            raise InputError("Use a positive page number")
        number = None
        if args.number is not None:
            if not re.fullmatch("[0-9]{1,6}", args.number) or not int(args.number) or args.page != 1:
                raise InputError("Use a positive PGDB number up to six digits and page 1")
            number = int(args.number)
            params = {"licenceNumber": number}
        else:
            params = {"name": name_query(args.name)}
        params.update(pageNumber=args.page - 1, pageSize=SIZE, currentlyLicensedOnly="false")

        def search(query):
            nonlocal info
            url = SEARCH + "?" + urlencode(query)
            info = provenance(url, OWNER)
            body = fetch(url)
            return parse(body, number, query["pageNumber"] + 1, info,
                         nztime.now().date().isoformat(), query.get("name"))

        term = params.get("name", "")
        if "'" not in term and "’" not in term:
            return search(params)
        other = term.replace("’", "'") if "’" in term else term.replace("'", "’")
        # A later 204 can just mean past the end. Use page one to decide
        # which spelling to page through, never merge two PGDB totals.
        first = search(dict(params, pageNumber=0))
        if args.page > 1:
            return search(params if first["results"] else dict(params, name=other))
        try:
            alternate = search(dict(params, name=other))
        except (nzfetch.FetchError, ValueError, KeyError, TypeError) as exc:
            if not first["results"]:
                raise
            # An optional spelling check must not discard a verified page.
            meta = first["meta"]
            meta.update(matched_query=term, partial=True,
                        alternate_search=dict(name=other, total=None, source_url=info["source_url"]))
            if isinstance(exc, nzfetch.FetchError) and exc.retry_after:
                meta["alternate_search"]["retry_after"] = exc.retry_after
            meta["notice"] += f" Showing {term}. Could not verify {other}. Its contact count is unknown."
            return first
        if not first["results"] and alternate["results"]:
            first, alternate = alternate, first
            term, other = other, term
        meta = first["meta"]
        meta["matched_query"] = term
        meta["alternate_search"] = dict(name=other, total=alternate["meta"]["total"],
                                        source_url=alternate["meta"]["source_url"])
        meta["notice"] += (f" Showing {term}. Separate PGDB search for {other} reported "
                           f"{alternate['meta']['total']} contacts. Use --name with that spelling for those entries.")
        return first
    except InputError as exc:
        return error_envelope(2, str(exc), info)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              info, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Unexpected PGDB listing: {exc}", info)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"{OWNER} | {info['source_url']} | retrieved {info['retrieved_at']}")
        print(f"Page {info['page']} | {info['returned']} of {info['total']} | {info['notice']}")
        for row in data["results"]:
            print(row["number"], row["name"])
            for key in ("registrations", "licences"):
                entries = row[key]
                if not entries:
                    print(" ", key, "not shown" if entries is None else "none listed")
                for entry in entries or []:
                    print(" ", " | ".join(f"{k}: {v}" for k, v in entry.items() if v is not None and v is not False))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
