#!/usr/bin/env python3
"""Read annual fire insurance levy amounts from SL 2024/255."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

URL = "https://www.legislation.govt.nz/secondary-legislation/pco-drafted/2024/255/en/latest/"
PUBLISHER = "Parliamentary Counsel Office"
LICENCE = "No copyright in New Zealand legislation. Other site content Crown copyright CC BY."
TITLE = "Fire and Emergency New Zealand (Levy) Regulations 2024"
NOTICE = ("Annual NZ amounts excluding GST. Property rates are cents per NZD 100 of the sum insured. "
          "Dwelling caps and the flat motor vehicle amount are NZD. Check exemptions and policy dates. "
          "Excludes mixed use, contract works and general commercial rates.")
TYPES = {"vehicle": 5, "residential": 7, "household": 8, "forest": 10, "livestock": 11}
ALIASES = {"motor vehicle": "vehicle", "motor vehicles": "vehicle", "residential property": "residential",
           "contents": "household", "household contents": "household", "household property": "household",
           "forests": "forest"}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def property_name(value):
    name = plain(value)
    return ALIASES.get(name, name)


def cell_text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def provision(page, number):
    pattern = (r'<div class="prov" id="(LMS\d+)">\s*<h5 class="prov">\s*'
               rf'<span class="label">{number}</span>(.*?)</h5>(.*?)(?=<div class="prov" id=|</html>)')
    (anchor, heading, body), = re.findall(pattern, page, re.S)
    section = body.partition('<div class="history">')[0]
    paragraphs = [cell_text(p).replace(" .", ".") for p in re.findall(r'<p class="text">(.*?)</p>', section, re.S)]
    # Only the numbered subprovision markers may be omitted from the wording.
    expected = len(re.findall(r'<p\b', section, re.I)) - section.count('<p class="subprov">')
    if (not paragraphs or len(paragraphs) != expected
            or re.search(r"<(?:del|s|strike|template)\b|<[^>]*\shidden\b|line-through|display\s*:\s*none",
                         heading + section, re.I)):
        raise ValueError(f"Check regulation {number}")
    return URL + "#" + anchor, cell_text(heading), paragraphs


def rate(page, kind, number):
    link, heading, lines = provision(page, number)
    row = dict(property_type=kind, regulation=number, url=link, annual_nzd_per_vehicle=None,
               annual_cents_per_100=None, annual_cap_nzd=None, cap_basis=None)
    if kind == "vehicle":
        line, = lines
        match = re.fullmatch(r"For the purposes of section 84\(2\) of the Act, the annual amount of levy "
                             r"payable in respect of a motor vehicle is \$(\d+(?:\.\d\d)?)\.", line)
        if heading != "Amount of levy payable for motor vehicles" or not match:
            raise ValueError("Check motor vehicle amount")
        row["annual_nzd_per_vehicle"] = match[1]
    elif kind in ("forest", "livestock"):
        line, = lines
        subject = "a forest" if kind == "forest" else "livestock"
        title = "forests" if kind == "forest" else "livestock"
        match = re.fullmatch(rf"The annual rate of levy payable in respect of {subject} is "
                             r"(\d+(?:\.\d+)?) cents for each \$100 of the sum insured\.", line)
        if heading != f"Rate of levy payable for {title}" or not match:
            raise ValueError("Check property basis and rate")
        row["annual_cents_per_100"] = match[1]
    else:
        price, cap = lines
        match = re.fullmatch(rf"The annual rate of levy payable in respect of {kind} property is "
                             r"(\d+(?:\.\d+)?) cents for each \$100 of the sum insured\.", price)
        basis = "per dwelling"
        if kind == "household":
            basis += " in or on which the household property is, or is usually, located"
        limit = re.fullmatch(rf"The maximum amount of levy payable per year for {kind} property is "
                             rf"\$(\d+(?:\.\d\d)?) {re.escape(basis)}\.", cap)
        if heading != f"Rate of levy payable for {kind} property" or not match or not limit:
            raise ValueError("Check property basis, rate and maximum")
        row.update(annual_cents_per_100=match[1], annual_cap_nzd=limit[1], cap_basis=basis)
    return row


def parse(page, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if (page.count("</html>") != 1 or "<!--" in page
            or re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\b)?next\b""", page, re.I)):
        raise ValueError("Incomplete or paginated legislation")
    intro = cell_text(page.split('<div class="prov"')[0])
    stamp, = set(re.findall(r"Secondary legislation In force Latest version as at (\d\d? [A-Za-z]+ \d{4}) "
                            r"\| SL 2024/255", intro))
    version = datetime.strptime(stamp, "%d %B %Y").date()
    _, heading, start = provision(page, 2)
    if TITLE not in intro or heading != "Commencement" or len(start) != 1:
        raise ValueError("Check instrument and commencement")
    effective = datetime.strptime(start[0], "These regulations come into force on %d %B %Y.").date()
    _, tax, gst = provision(page, 17)
    if (max(version, effective) > today or tax != "Amount of levy payable exclusive of GST"
            or gst != ["An annual amount or rate of levy payable under these regulations is exclusive of GST."]):
        raise ValueError("Check dates or GST basis")
    rows, skipped = [], []
    for kind, number in TYPES.items():
        try:
            rows.append(rate(page, kind, number))
        except ValueError:
            skipped.append(f"Regulation {number} ({kind})")
    if not rows:
        raise ValueError("Incomplete levy provisions")
    return version.isoformat(), effective.isoformat(), rows, skipped


def lookup(argv, today=None):
    today = today or datetime.now(NZ).date()
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--property", type=property_name, choices=TYPES)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        body, _, final_url = nzfetch.fetch_bytes(
            URL, allowed_hosts={"www.legislation.govt.nz"}, timeout=25, max_bytes=5_000_000)
        if final_url != URL:
            raise ValueError("Unexpected source redirect")
        page = body.decode("utf-8")
        if not page.strip():
            raise nzfetch.Blocked("Empty response from NZ Legislation. Try a home connection.")
        version, effective, rows, skipped = parse(page, today)
        results = [r for r in rows if not args.property or r["property_type"] == args.property]
        if not results:
            raise ValueError("Cannot verify requested levy. " + ", ".join(skipped))
        meta = provenance(URL, PUBLISHER, licence=LICENCE, latest_data=version)
        meta.update(total=len(rows) + len(skipped), returned=len(results), paging_complete=True, notice=NOTICE,
                    timezone="Pacific/Auckland", commencement=effective, gst_included=False,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        return result_envelope(results, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 5
        else:
            code = 6
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        return error_envelope(code, message, provenance(URL, PUBLISHER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(TITLE, "| version", meta["latest_data"], "| commencement", meta["commencement"])
        print(meta["returned"], "of", meta["total"], "categories.", meta["notice"])
        if meta["partial"]:
            print("Partial results. Skipped", meta["skipped_count"], *meta["skipped"])
        for row in data["results"]:
            if row["property_type"] == "vehicle":
                amount = f"${row['annual_nzd_per_vehicle']} per motor vehicle"
            else:
                amount = f"{row['annual_cents_per_100']} cents per $100 insured"
                if row["annual_cap_nzd"] is not None:
                    amount += f", maximum ${row['annual_cap_nzd']} {row['cap_basis']}"
            print(row["property_type"], amount, row["url"], sep=" | ")
        print(URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
