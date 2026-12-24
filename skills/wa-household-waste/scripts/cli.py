#!/usr/bin/env python3
"""Read WALGA's WA permanent household hazardous waste facility tables."""
import argparse
import html
import json
import re
import sys
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch

URL = "https://walga.asn.au/policy-and-advocacy/our-policy-areas/waste/programs/household-hazardous-waste-%28hhw%29"
OWNER = "Western Australian Local Government Association"
RIGHTS = "© WALGA. Personal non-commercial use in original form only. https://walga.asn.au/intellectual-property"
NOTICE = ("Undated permanent HHW directory. Hours are local WA schedules. Keep all exceptions. "
          "Current opening and acceptance of any specific item are unknown. See WALGA for limits and exclusions.")
HEADINGS = ["HHW Facility", "Managed By", "Location", "Hours of Operation", "Contact"]
TABLES = {"metro": "Metropolitan Facilities", "regional": "Non Metropolitan Facilities"}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def visible(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def cells(row, tag):
    pattern = rf"<{tag}\b([^>]*)>(.*?)</{tag}>"
    if re.sub(pattern, "", row, flags=re.S).strip():
        raise ValueError("Unexpected content between table cells")
    result = []
    for attrs, body in re.findall(pattern, row, re.S):
        if re.search("rowspan|colspan", attrs, re.I) or re.search(r"<(?!/?p>|br\s*/?>)", body):
            raise ValueError("Changed table cell layout")
        value = "\n".join(visible(p) for p in re.split(r"</p>|<br\s*/?>", body) if visible(p))
        if not value:
            raise ValueError("Blank facility field")
        result.append(value)
    if len(result) != len(HEADINGS):
        raise ValueError("Missing or extra table column")
    return result


def parse(page):
    if (not page.rstrip().endswith("</html>") or "\ufffd" in page or 'rel="next"' in page
            or page.count("<table") != len(TABLES) or "Household Hazardous Waste Permanent Facilities" not in page):
        raise ValueError("Incomplete or unexpected WALGA directory")
    total, = re.findall(r"\b(\d+) Household Hazardous Waste \(HHW\) Permanent Facilities in WA", visible(page))
    tables = re.findall(r'<table title="([^"]+)"[^>]*>(.*?)</table>', page, re.S)
    if [name for name, _ in tables] != list(TABLES.values()):
        raise ValueError("Missing or unexpected HHW tables")
    sites = []
    for title, table in tables:
        parts = re.fullmatch(
            r"\s*<thead>\s*<tr>(.*?)</tr>\s*</thead>\s*<tbody>(.*?)</tbody>\s*", table, re.S
        )
        if not parts:
            raise ValueError("Missing table header or body")
        header, body = parts.groups()
        if cells(header, "th") != HEADINGS or not body.strip() or re.sub(r"<tr>.*?</tr>", "", body, flags=re.S).strip():
            raise ValueError("Changed HHW headings or rows")
        for raw in re.findall(r"<tr>(.*?)</tr>", body, re.S):
            facility, manager, location, hours, phone = cells(raw, "td")
            if (not re.search(r"\d+(?::\d+)?\s*(?:am|pm)", hours, re.I)
                    or not re.search("closed[^)]*(Christmas|Public Holidays)", hours, re.I) or not re.search(r"\d{3}", phone)):
                raise ValueError("Incomplete hours, exceptions or phone number")
            sites.append(dict(table=title, facility=facility, manager=manager, location=location,
                              hours=hours, contact=phone))
    if not sites or len(sites) != int(total) or len({r["facility"].casefold() for r in sites}) != len(sites):
        raise ValueError("Missing or duplicate facilities relative to WALGA's published total")
    return sites


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--area", choices=TABLES, help="directory table")
    parser.add_argument("--search", help="part of a facility name, location or managing council")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.search)
        if args.search is not None and not term:
            raise Invalid("Supply a non-blank search")
        sites = parse(nzfetch.fetch_text(URL, allowed_hosts={"walga.asn.au"}, timeout=15, max_bytes=750_000))
        rows = [r for r in sites if (not args.area or r["table"] == TABLES[args.area])
                and any(term in plain(r[k]) for k in ("facility", "location", "manager"))]
        if not rows:
            raise Invalid("No matching permanent facility in this table. Try omitting the filters.")
        meta = provenance(URL, OWNER, licence=RIGHTS)
        meta.update(total=len(sites), returned=len(rows), paging_complete=True, latest_data=None,
                    time_zone="Australia/Perth", warning=NOTICE)
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Network error: {exc}. This site may require an Australian connection.",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify WALGA facility list: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{returned} of {total} | AWST | retrieved {retrieved_at}".format(**meta))
        print(OWNER, RIGHTS, URL, NOTICE, sep="\n")
        for row in data["results"]:
            print(row["table"])
            for label, key in zip(HEADINGS, ("facility", "manager", "location", "hours", "contact")):
                print(label, "|", row[key])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
