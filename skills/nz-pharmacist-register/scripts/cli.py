#!/usr/bin/env python3
"""Read the Pharmacy Council of New Zealand public pharmacist search."""
import argparse
from collections import Counter
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Pharmacy Council of New Zealand"
SOURCE = "https://pharmacycouncil.org.nz/search-register/"
HOST = "api2.pharmacycouncil.org.nz"
API = f"https://{HOST}/public_register/v1"
NOTICE = ("Search coverage and register update time unknown. Registration date is historical. "
          "Confirm the current entry and conditions with the Council.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(path, **params):
    url = f"{API}/{path}?" + urlencode(params)
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=12, max_bytes=500_000,
                                         accept="application/json,*/*", expect_json=True)
    requested, landed = urlsplit(url), urlsplit(final)
    query = {k: v for k, v in parse_qs(landed.query, keep_blank_values=True, errors="strict").items()
             if not k.startswith("utm_")}
    if (landed.scheme != requested.scheme or landed.netloc != requested.netloc or landed.fragment
            or landed.path not in (requested.path, requested.path + "/")
            or query != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the register query")
    payload = json.loads(body.decode("utf-8"))
    if (not isinstance(payload, dict) or set(payload) != {"status", "details"}
            or payload["status"] != "ok" or not isinstance(payload["details"], dict)):
        raise ValueError("Unexpected Pharmacy Council response")
    return payload["details"]


def text(value, optional=False):
    if not isinstance(value, str) or "\ufffd" in value or any(ord(c) < 32 and c not in "\r\n\t" for c in value):
        raise ValueError("Unreadable pharmacist field")
    if optional and not value.strip():
        return None
    if not value.strip():
        raise ValueError("Missing pharmacist field")
    return value.strip()


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def spellings(query):
    # The Council distinguishes apostrophes from their typographic variants.
    normal = re.sub("[‘’ʻʼ´`＇]", "'", query)
    normal = re.sub("[‐‑‒–—―−]", "-", normal)
    normal = " ".join(normal.strip('“”"').split())
    folded = "".join(c for c in unicodedata.normalize("NFKD", normal)
                     if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    variants = [query, normal, folded]
    if re.fullmatch(r"[Oo][^\W\d_]{2,}", folded):
        variants.append(folded[0] + "'" + folded[1:])
    if "'" in folded or "-" in folded:
        variants.append(plain(folded))
    return dict.fromkeys(v for v in variants if len(v) >= 2)


def candidates(query, number):
    for spelling in ([query] if number else spellings(query)):
        data = fetch("search", query=spelling)
        if set(data) != {"results"} or not isinstance(data["results"], list):
            raise ValueError("Changed search structure or pagination")
        entries = data["results"]
        if entries:
            break
    ids = Counter(e["id"] for e in entries if isinstance(e, dict) and type(e.get("id")) is int)
    skipped, matches = [], []
    for pos, entry in enumerate(entries, 1):
        rid = entry.get("id") if isinstance(entry, dict) else None
        label = f"Search row {pos}"
        try:
            if type(rid) is not int or rid <= 0:
                raise ValueError("Missing registration number")
            label += f" (#{rid})"
            if ids[rid] > 1:
                raise ValueError("Repeated registration number")
            name = text(entry.get("fullname"))
            if not number or str(rid) == query:
                matches.append(dict(number=str(rid), name=name))
        except ValueError as exc:
            skipped.append(f"{label}: {exc}")
    if entries and not matches:
        if skipped:
            raise ValueError(f"No verifiable match. {skipped[0]}")
        raise Invalid("No matching entry returned. This cannot establish registration status.")
    return matches, len(entries), skipped, spelling


def details(row, today):
    record = fetch("lookup", id=row["number"])
    if (type(record["id"]) is not int or str(record["id"]) != row["number"]
            or plain(text(record["fullname"])) != plain(row["name"])):
        raise ValueError("Register detail does not match the selected search entry")
    if "reg_num" in record and str(record["reg_num"]) != row["number"]:
        raise ValueError("Conflicting registration numbers")
    value = text(record["regdate"])
    if not re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", value):
        raise ValueError("Unexpected registration date")
    registered = datetime.strptime(value, "%d/%m/%Y").date()
    if registered > today:
        raise ValueError("Future registration date")
    row.update(registration_date=registered.isoformat(), listed_status=text(record["status"]),
               scopes=text(record["scopeofpractice"]), conditions=text(record["conditions"], optional=True))
    issues = []
    for source, field in (("quals", "qualifications"), ("region", "region")):
        value = record.get(source)
        try:
            row[field] = text(value, optional=True) if value is not None else None
        except ValueError:
            row[field] = None
            issues.append(f"Unreadable {field}")
    return issues


def run(argv):
    info = provenance(SOURCE, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--name", help="first or last name search, at least two characters")
    group.add_argument("--number", help="exact registration number")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        by_number = args.number is not None
        query = (args.number if by_number else args.name).strip()
        if by_number:
            if not re.fullmatch(r"[1-9][0-9]{1,9}", query):
                raise Invalid("Supply the displayed numeric registration number")
        elif (not 2 <= len(query) <= 100 or not any(c.isalpha() for c in query)
              or not query.replace("\u00a0", " ").isprintable()):
            raise Invalid("Supply 2 to 100 characters of a pharmacist name")
        rows, count, skipped, spelling = candidates(query, by_number)
        # A surviving row from an ambiguous name search is not a unique match.
        include = len(rows) == 1 and (by_number or count == 1)
        issues = details(rows[0], nztime.now().date()) if include else []
        info = provenance(SOURCE, OWNER)
        info.update(returned=len(rows), displayed_matches=count, total=None, paging_complete=None,
                    register_updated=None, details_included=include, notice=NOTICE, partial=bool(skipped or issues),
                    skipped_count=len(skipped), skipped=skipped + issues,
                    matched_spelling=spelling if rows and spelling != query else None)
        if info["matched_spelling"]:
            info["notice"] += f" Alternate spelling matched: {spelling}. Confirm identity."
        if skipped:
            info["notice"] += f" Partial search. Skipped {len(skipped)} entries."
        if not rows:
            info["notice"] = "No entries listed. Registration status unknown. " + NOTICE
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), info)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              info, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify pharmacist entry: {exc}", info)


def main(argv):
    out = run(argv)
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif "error" in out:
        print(out["error"]["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(OWNER, SOURCE, "retrieved", meta["retrieved_at"])
        print(meta["returned"], "returned from", meta["displayed_matches"], "displayed.", meta["notice"])
        for issue in meta["skipped"]:
            print("Skipped", issue)
        if meta["displayed_matches"] > 1 and not meta["details_included"]:
            print("Multiple entries. Use --number to check an individual entry.")
        for row in out["results"]:
            print(row["number"], row["name"])
            if meta["details_included"]:
                print("Registered", row["registration_date"], "|", row["listed_status"])
                print("Qualifications", row["qualifications"] or "unknown", "| Region", row["region"] or "unknown")
                print("Scopes", row["scopes"], "| Conditions", row["conditions"] or "unknown")
    return out.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
