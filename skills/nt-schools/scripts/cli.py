#!/usr/bin/env python3
"""Read the public NT Schools Directory CSV, excluding staff and contact fields."""
import html
import re
import unicodedata
import argparse
import csv
import io
import json
from pathlib import Path
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE = "https://directory.ntschools.net/api/School/GetPublicSchoolListAsCsv"
OWNER = "Northern Territory Department of Education and Training"
LICENCE = ("© Northern Territory of Australia (Department of Education and Training) 2024. "
           "CSV reuse terms unconfirmed. https://education.nt.gov.au/about/copyright-and-terms-of-use")
HEADER = ("Name,Physical Address,Postal Address,Region,URI,Email,Telephone Number,Fax Number,Sector,"
          "Is FAFT School,Is Pre School,Is Primary School,Is Middle School,Is Senior School,Principal,"
          "NTG Remote Definition").split(",")
FLAGS = ("faft", "preschool", "primary", "middle", "senior")
REGIONS = ("Barkly", "Big Rivers", "Central", "Darwin", "East Arnhem", "Top End")
MIN_ROWS = 250
NOTE = ("Undated directory. Currency and coverage unknown. Includes campuses, preschools and other services. "
        "Published flags can conflict with names. A No flag cannot rule out a programme. "
        "Region filters exclude entries without a region. Addresses can be incomplete.")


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


def directory_text(text, key):
    if key == "name":
        text = re.sub(r"\bst\.(?=\s|$)", "st", text)
        return re.sub(r"\bpre school\b", "preschool", text)
    aliases = {"rd": "road", "st": "street", "ave": "avenue", "dr": "drive"}
    return re.sub(r"\b(rd|st|ave|dr)\b\.?", lambda m: aliases[m[1]], text)


def contains(value, term, key):
    text = plain(value)
    if term in text:
        return True
    expanded = directory_text(text, key)
    query = directory_text(term, key)
    if key == "name" and (term == "st." or term.startswith("st. ")):
        return re.search(r"\bst\b" + re.escape(query[2:]), expanded) is not None
    return query in expanded


def optional(value):
    return None if value.casefold() in ("", "n/a") else value


def parse(raw):
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig", errors="replace"), newline=""), strict=True)
    if next(reader, None) != HEADER:
        raise ValueError("Unexpected public directory header")
    rows, skipped, regions = [], [], set()
    for record in reader:
        fields = [v.strip() for v in record]
        if len(fields) != len(HEADER):
            skipped.append(str(reader.line_num))
            continue
        region = optional(fields[3])
        if region in REGIONS:
            regions.add(region)
        if (not optional(fields[0]) or (region and region not in REGIONS)
                or any("\ufffd" in value for value in fields)
                or any(flag not in ("Yes", "No") for flag in fields[9:14])):
            name = optional(fields[0])
            skipped.append(f"{reader.line_num} ({name})" if name else str(reader.line_num))
            continue
        rows.append(dict(name=fields[0], physical_address=optional(fields[1]), region=optional(fields[3]),
                         sector=optional(fields[8]), published_flags=dict(zip(FLAGS, fields[9:14])),
                         ntg_remote_definition=optional(fields[15])))
    if reader.line_num == 1 and raw.endswith(b"\n"):
        return [], []
    if (not rows or len(rows) + len(skipped) < MIN_ROWS or not raw.endswith(b"\n")
            or len(fields) != len(HEADER) or not fields[0].startswith("Z") or regions != set(REGIONS)):
        raise ValueError("Directory may be truncated or region labels have changed")
    return rows, skipped


def lookup(args):
    terms = {}
    for key in ("name", "address"):
        value = getattr(args, key)
        if value is not None and not plain(value):
            raise InputError(f"--{key} cannot be blank")
        terms[key] = plain(value)
    raw, _, final = nzfetch.fetch_bytes(SOURCE, timeout=30, max_bytes=1000000, allowed_hosts={"directory.ntschools.net"})
    if final.rstrip("/") != SOURCE:
        raise ValueError("Unexpected school directory endpoint or filter")
    meta = provenance(SOURCE, OWNER, licence=LICENCE)
    rows, skipped = parse(raw)
    found = [r for r in rows if (not args.region or r["region"] == args.region)
             and (not args.sector or plain(r["sector"]) == args.sector)
             and (not args.stage or r["published_flags"][args.stage] == "Yes")
             and contains(r["name"], terms["name"], "name")
             and contains(r["physical_address"], terms["address"], "address")]
    meta.update(total_entries=len(rows), matched_entries=len(found), paging_complete=True, partial=bool(skipped),
                skipped_count=len(skipped), skipped_records=skipped,
                entries_without_region=sum(r["region"] is None for r in rows), note=NOTE)
    if skipped:
        meta["note"] = f"Skipped {len(skipped)} unreadable directory records on lines {', '.join(skipped)}. " + NOTE
    if not rows:
        meta.update(partial=True, note="No schools listed. Header only, directory coverage unknown. " + NOTE)
    elif not found and skipped:
        return error_envelope(6, "No verified match in partial directory", meta)
    elif not found:
        return error_envelope(2, "No matching directory entries. Coverage unknown", meta)
    return result_envelope(found, meta)


def show(data):
    meta = data["meta"]
    print(f"{OWNER} · {SOURCE} · retrieved {meta['retrieved_at']}")
    print(f"{meta['matched_entries']} of {meta['total_entries']} entries in one CSV · "
          f"{meta['entries_without_region']} without a region")
    print(meta["note"])
    for row in data["results"]:
        print(f"\n{row['name']} · {row['physical_address'] or 'address unknown'}")
        print(f"Region {row['region'] or 'unknown'} · sector {row['sector'] or 'unknown'} · "
              f"NTG remote definition {row['ntg_remote_definition'] or 'unknown'}")
        print(" · ".join(f"{key} {value}" for key, value in row["published_flags"].items()))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", type=lambda v: plain(v).title(), choices=REGIONS)
    parser.add_argument("--name", help="directory name contains this text")
    parser.add_argument("--address", help="physical address contains this text")
    parser.add_argument("--sector", type=plain, choices=("government", "independent", "christian", "catholic"))
    parser.add_argument("--stage", type=lambda v: plain(v).replace(" ", ""), choices=FLAGS,
                        help="include only entries with Yes for this published flag")
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, csv.Error, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"Directory unavailable: {exc}. Some cloud requests time out. Try a home connection."
        else:
            code = 2 if isinstance(exc, InputError) else 6
            message = str(exc)
        data = error_envelope(code, message, provenance(SOURCE, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        show(data)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
