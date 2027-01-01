#!/usr/bin/env python3
"""Read one page of NZ Teaching Council public search results."""
import argparse
from collections import Counter
import html
import json
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Teaching Council of Aotearoa New Zealand"
HOST = "teachingcouncil.nz"
REGISTER = "https://" + HOST + "/en/find-a-registered-teacher"
ENDPOINT = "https://" + HOST + "/api/salesforce/integration/teacher-registrations"
PAGE_SIZE = 20
NOTICE = ("Search results can include historical entries. Register update date and overall coverage "
          "unknown. Keep annotations with the category and expiry. Identity and eligibility unverified.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def read_source(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000,
        accept="application/json,*/*", expect_json=True)
    requested, landed = urlsplit(url), urlsplit(final)
    if (landed.scheme != "https" or landed.netloc.lower() not in (requested.netloc, requested.netloc + ":443")
            or landed.path not in (requested.path, requested.path + "/")
            or sorted(parse_qsl(landed.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(requested.query, keep_blank_values=True, errors="strict"))):
        raise ValueError("Unexpected destination or changed request parameters")
    return json.loads(body.decode("utf-8", "replace"))


def text(value, optional=False):
    if optional and value is None:
        return None
    if not isinstance(value, str) or "\ufffd" in value or (not optional and not value.strip()):
        raise ValueError("Missing or corrupt Teaching Council field")
    return value.strip() or None


def plain(text):
    """Compare names without changing the register's displayed spelling."""
    text = re.sub("[\"'\x60\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def name_part(value, minimum):
    # Preserve macrons in requests. The Council distinguishes different spellings.
    term = " ".join(unicodedata.normalize("NFC", value).split())
    term = re.sub("[\u00b4\u02bb\u02bc\u2018-\u201b\u2032\uff07]", "'", term)
    term = re.sub(r"\s*[-\u2010-\u2015\u2212]\s*", "-", term)
    if sum(c.isalpha() for c in term) < minimum or any(not c.isalpha() and c not in " -'" for c in term):
        raise InputError("Use a surname of at least two letters, optionally followed by a comma and first name or initial")
    return term


def record(item, args, today):
    number = text(item["registrationNumber"])
    surname = text(item["surName"])
    first = text(item["firstName"])
    category = text(item["registrationCategory"])
    if not re.fullmatch("[0-9]{6,}", number) or (args.number and number != args.number):
        raise ValueError("Unexpected registration number in search results")
    if args.surname and plain(args.surname) not in plain(surname):
        raise ValueError("Returned surname does not match the query")
    if args.surname and not plain(first).startswith(plain(args.first)):
        raise ValueError("Returned first name does not match the query")
    if args.lat != (category == "LAT"):
        raise ValueError("Unexpected teacher or LAT search category")
    expiry = text(item["certificateExpiry"], optional=True)
    if expiry and date.fromisoformat(expiry).isoformat() != expiry:
        raise ValueError("Unexpected certificate expiry format")
    return dict(first_name=first, surname=surname, registration_number=number,
                certification_category=category, certificate_expiry=expiry,
                expiry_date_passed=expiry < today if expiry else None,
                annotations=text(item["annotations"], optional=True))


def parse(data, args, info, today):
    if not isinstance(data, list):
        raise ValueError("Expected the Teaching Council search array")
    total = len(data)
    # A numeric ID is malformed but can still conflict with a readable row.
    # Never convert the string IDs to integers, as leading zeros matter.
    numbers = Counter(str(item["registrationNumber"]).strip() for item in data
                      if isinstance(item, dict) and isinstance(item.get("registrationNumber"), (str, int)))
    rows, skipped, details = [], [], []
    for pos, item in enumerate(data, 1):
        try:
            row = record(item, args, today)
            if numbers[row["registration_number"]] != 1:
                raise ValueError("Repeated registration number")
        except (ValueError, KeyError, TypeError):
            skipped.append(pos)
            number = item.get("registrationNumber") if isinstance(item, dict) else None
            valid = isinstance(number, str) and re.fullmatch("[0-9]{6,}", number.strip())
            details.append(dict(position=pos, registration_number=number.strip() if valid else None))
            continue
        rows.append(row)
    info.update(partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, skipped_records=details)
    if skipped and not rows:
        raise ValueError("No unambiguous records. Verify directly on the register.")
    rows.sort(key=lambda r: (r["surname"].casefold(), r["first_name"].casefold(), r["registration_number"]))
    start = (args.page - 1) * PAGE_SIZE
    if start and start >= len(rows):
        raise InputError(f"Page outside {len(rows)} readable records")
    selected = rows[start:start + PAGE_SIZE]
    info.update(search="LAT" if args.lat else "Teacher", register_url=REGISTER, register_updated=None,
                page=args.page, returned=len(selected), total=total, paging_complete=len(selected) == total,
                next_page=args.page + 1 if start + PAGE_SIZE < len(rows) else None, nz_date=today,
                notice=("Partial page of search results. " if len(selected) < len(rows) else "") + NOTICE)
    if not data:
        info["notice"] += " No records listed. Registration unknown."
    return result_envelope(selected, info)


def run(argv):
    info = provenance(REGISTER, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--surname", help="Surname or fragment, at least two letters, optionally 'Surname, First' or 'Surname, J'")
    group.add_argument("--number", help="Registration number, including any leading zero")
    parser.add_argument("--lat", action="store_true", help="Search Limited Authority to Teach holders")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.page < 1:
            raise InputError("Supply a positive page number")
        if args.number is not None:
            if not re.fullmatch("[0-9]{6,}", args.number) or args.page != 1:
                raise InputError("Use at least six digits and page 1 for number searches")
            query = {"searchType": "registration", "reg": args.number}
        else:
            family, comma, first = args.surname.partition(",")
            args.surname = name_part(family, 2)
            args.first = name_part(first, 1) if comma else ""
            query = {"searchType": "name", "firstname": args.first, "surname": args.surname}
        if args.lat:
            query["lat"] = "true"
        url = ENDPOINT + "?" + urlencode(query)
        info["source_url"] = url
        data = read_source(url)
        if data == [] and args.surname and "-" in args.surname:
            query["surname"] = args.surname.replace("-", " ")
            info["initial_source_url"] = url
            url = ENDPOINT + "?" + urlencode(query)
            info["source_url"] = url
            data = read_source(url)
        info.update(provenance(url, OWNER))
        result = parse(data, args, info, nztime.now().date().isoformat())
        if "initial_source_url" in info:
            info["notice"] += " Hyphenated surname returned no records. Showing the spaced search."
        return result
    except InputError as exc:
        return error_envelope(2, str(exc), info)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        hint = " Query may be too broad. Try the registration number." if exc.status == 500 else ""
        return error_envelope(code, f"network error: {exc}{hint}", info, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Unable to verify Teaching Council results: {exc}", info)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"{OWNER} | {info['source_url']} | retrieved {info['retrieved_at']}")
        print(f"{info['search']} page {info['page']} | {info['returned']} of {info['total']} | {info['notice']}")
        if info["partial"]:
            print("Partial results. Skipped", info["skipped_count"], "source rows", info["skipped_records"])
        for row in data["results"]:
            print(f"{row['registration_number']} | {row['first_name']} {row['surname']} | {row['certification_category']}")
            past = " (date passed)" if row["expiry_date_passed"] else ""
            print(f"  Expiry {row['certificate_expiry'] or 'unknown'}{past} | Notes {row['annotations'] or 'none shown'}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
