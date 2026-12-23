#!/usr/bin/env python3
"""Read Hamilton City Council's published kennel dog entries."""
import argparse
from collections import Counter
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "hamilton.govt.nz"
URL = f"https://{HOST}/dogs-and-other-animals/dogs/lost-and-found-dogs"
OWNER = "Hamilton City Council"
LICENCE = "© Hamilton City Council. Personal, informational and non-commercial use only."
NOTICE = ("Found dates are local NZ dates. No update time. Entries may be outdated or repeated. "
          "Identity, current custody and completeness unknown. Counts are table rows.")
FIELDS = ["Breed", "Colour", "Gender", "Date", "Location"]


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))


def parse(page, today):
    if "</html>" not in page or re.search(r'rel="next"|>Load more<|class="pagination', page, re.I):
        raise ValueError("Incomplete or paged register")
    section, = re.findall(r'<section class="kennels-result">(.*?)</section>', page, re.S)
    if "<h2>Kennel dogs</h2>" not in section or section.count("<table") != 1:
        raise ValueError("Missing kennel results")
    table, = re.findall(r'<table class="results">(.*?)</table>', section, re.S)
    header, body = table.split("<tbody>")
    expected = ["Breed", "Colour", "Gender", "Date found", "Location found"]
    if [clean(x) for x in re.findall(r"<th>(.*?)</th>", header, re.S)] != expected:
        raise ValueError("Changed register headings")
    records = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    if (not records or "</tbody>" not in body or body.count("<tr") != len(records)
            or body.count("</tr>") != len(records) or body.count("<td") != len(records)*5):
        raise ValueError("Empty or incomplete register. Dogs in care unknown")
    entries = []
    for record in records:
        fields = re.findall(r'<td title="([^"]+)">(.*?)</td>', record, re.S)
        if [k for k, _ in fields] != FIELDS:
            raise ValueError("Unexpected dog columns")
        breed, colour, sex, found, location = [clean(x) or None for _, x in fields]
        if not found or not (breed or colour or location):
            raise ValueError("Missing found date or description")
        stamp = datetime.strptime(found, "%b %d, %Y").date()
        if stamp > today:
            raise ValueError("Future found date")
        entries.append((breed, colour, sex, stamp.isoformat(), location))
    counts = Counter(entries)
    return [dict(row=i, breed=v[0], colour=v[1], gender=v[2], date_found=v[3],
                 location_found=v[4], identical_rows=counts[v]) for i, v in enumerate(entries, 1)]


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    for field in ("breed", "colour", "location"):
        parser.add_argument("--" + field)
    parser.add_argument("--gender", choices=("male", "female"), type=str.lower)
    parser.add_argument("--found", help="exact local date YYYY-MM-DD")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.found:
            try:
                if date.fromisoformat(args.found).isoformat() != args.found:
                    raise ValueError
            except ValueError:
                raise Invalid("Supply the date as YYYY-MM-DD") from None
        terms = {k: fold(v.strip()) for k, v in [("breed", args.breed), ("colour", args.colour),
                 ("location_found", args.location), ("date_found", args.found)] if v is not None}
        if not all(terms.values()):
            raise Invalid("Supply non-empty filters")
        page = nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=15, max_bytes=1500000)
        rows = parse(page, datetime.now(NZ).date())
        selected = [r for r in rows if (not args.gender or args.gender == fold(r["gender"] or ""))
                    and all(term in fold(r[k] or "") for k, term in terms.items())]
        if not selected:
            raise Invalid("No matching published entries. Current custody unknown.")
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=max(r["date_found"] for r in rows))
        meta.update(latest_data_kind="most recent found date on page", listed=len(rows), returned=len(selected),
                    total=len(selected), paging_complete=True, notice=NOTICE)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify kennel entries ({exc}). Check the register.", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "|", meta["total"], "of", meta["listed"], "rows | latest find", meta["latest_data"])
        print(NOTICE)
        for row in data["results"]:
            print(row["row"], row["date_found"], row["breed"] or "unknown", row["colour"] or "unknown",
                  row["gender"] or "unknown", row["location_found"] or "unknown",
                  "identical rows", row["identical_rows"], sep=" | ")
        print(LICENCE, URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
