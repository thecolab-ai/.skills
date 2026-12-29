#!/usr/bin/env python3
"""Read Kidney Health Australia's dialysis unit directory."""
import html
import unicodedata
import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Kidney Health Australia"
URL = "https://kidney.org.au/wp-content/uploads/dialysis-centre/locations_info.json"
GUIDE = "https://kidney.org.au/ways-we-help/find-a-dialysis-unit/"
CREDIT = "© Kidney Health Australia. Permission or appropriate referencing required."
NOTE = ("Undated listings. Contact details and treatment availability unverified. "
        "Kidney Health Australia cautions that many units do not accept holiday dialysis patients.")
STATES = {
    "ACT": "australian capital territory", "NSW": "new south wales",
    "NT": "northern territory", "QLD": "queensland", "SA": "south australia",
    "TAS": "tasmania", "VIC": "victoria", "WA": "western australia",
}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def state_code(value):
    term = plain(value)
    return next((code for code, name in STATES.items() if term == name), term.upper())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    if isinstance(value, str) and not re.search(r"[\ufffd\ud800-\udfff]", value):
        return value.strip() or None
    return None


def contact_number(value):
    number = text(value)
    if number and re.fullmatch(r"[0-9]{8}|[0-9]{10}", number.replace(" ", "")):
        return number
    return None


def unit(item):
    if not isinstance(item, dict):
        raise ValueError("Invalid unit")
    name, kind, address = (text(item.get(k)) for k in ("name", "type", "address"))
    if not name or not address or kind not in ("Dialysis Unit - Public", "Dialysis Unit - Private"):
        raise ValueError("Unrecognised unit")
    parts = [v.strip() for v in address.split(",")]
    postcode = None
    if parts[-1] not in STATES:
        suffix = parts.pop()
        if re.fullmatch(r"[0-9]{4}", suffix):
            postcode = suffix
    if len(parts) < 3 or parts[-1] not in STATES or not parts[-2]:
        raise ValueError("Unrecognised address")
    row = dict(name=name, type=kind, address=address, phone=contact_number(item.get("number")),
               suburb=parts[-2], state=parts[-1], postcode=postcode)
    if item.get("fax") is not None:
        row["fax"] = contact_number(item["fax"])
    return row


def unique_fields(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        # Keep a diagnostic label only. Never choose between conflicting values.
        names = [text(v) for k, v in pairs if k == "name" and text(v)]
        return {"name": " / ".join(names)}
    return record


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts=["kidney.org.au"], timeout=15, max_bytes=1_000_000,
        expect_json=True, accept="application/json,*/*")
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != "https" or received.hostname != requested.hostname
            or received.path.removesuffix("/") != requested.path.removesuffix("/")
            or received.query):
        raise ValueError("Redirect changed the requested source page")
    return json.loads(body.decode("utf-8", "replace"), object_pairs_hook=unique_fields)


def lookup(args):
    if args.postcode is not None and not re.fullmatch(r"[0-9]{4}", args.postcode):
        raise InputError("Expected a four-digit postcode")
    if any(v is not None and not plain(v) for v in (args.suburb, args.name)):
        raise InputError("Supply a non-empty name or suburb")

    data = fetch_page(URL)
    if not isinstance(data, list) or not data:
        raise ValueError("Missing or unexpected unit list")
    results, skipped, unknown = [], [], []
    for pos, item in enumerate(data, 1):
        try:
            row = unit(item)
        except ValueError:
            name = text(item.get("name")) if isinstance(item, dict) else None
            skipped.append(f"entry {pos} ({name or 'unknown unit'})")
            continue
        if ((args.type and row["type"] != "Dialysis Unit - " + args.type.title())
                or (args.state and row["state"] != args.state)
                or (args.name and plain(args.name) not in plain(row["name"]))
                or (args.suburb and plain(args.suburb) != plain(row["suburb"]))):
            continue
        if args.postcode and row["postcode"] != args.postcode:
            if row["postcode"] is None:
                skipped.append(f"entry {pos} ({row['name']}): unknown postcode")
            continue
        missing = [k for k, v in row.items() if v is None]
        if missing:
            unknown.append(dict(entry=pos, name=row["name"], fields=missing))
        results.append(row)

    meta = provenance(URL, OWNER, licence=CREDIT)
    meta.update(directory_url=GUIDE, latest_data=None, warning=NOTE, total=len(data), returned=len(results),
                paging_complete=True, partial=bool(skipped or unknown), skipped_count=len(skipped),
                skipped=skipped, unknown=unknown)
    if not results:
        if skipped:
            return error_envelope(6, "No verified match in partial directory. Listings unknown.", meta)
        return error_envelope(2, "No matching listing in this directory", meta)
    return result_envelope(results, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="part of a unit name")
    parser.add_argument("--suburb")
    parser.add_argument("--state", type=state_code, choices=STATES, help="state or territory name or abbreviation")
    parser.add_argument("--postcode")
    parser.add_argument("--type", type=str.lower, choices=("public", "private"))
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, RecursionError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify dialysis directory: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(URL, OWNER, licence=CREDIT),
                              retry_after=getattr(exc, "retry_after", None))

    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        if meta.get("partial"):
            print(f"Partial results, {meta['skipped_count']} skipped", *meta["skipped"], sep=" | ", file=sys.stderr)
            for item in meta["unknown"]:
                print(item["name"], "unknown", ", ".join(item["fields"]), file=sys.stderr)
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        else:
            print(f"{CREDIT} {GUIDE}")
            print(f"{URL} | retrieved {meta['retrieved_at']} | {meta['returned']} of {meta['total']} entries")
            print(meta["warning"])
            for row in data["results"]:
                fax = ["fax " + row["fax"]] if row.get("fax") else []
                print(row["name"], row["type"], row["address"], row["phone"] or "phone unknown", *fax, sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
